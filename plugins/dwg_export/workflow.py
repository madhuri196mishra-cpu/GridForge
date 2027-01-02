"""Validated multi-drawing export orchestration for the DWG plugin.

The workflow accepts immutable plan builders and the plugin-owned exporter.
It has no UI, Qt, Core, or project-mutation dependencies. Each drawing is
built independently and all requested drawings are staged before publication.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from time import time_ns
from uuid import uuid4
from dataclasses import dataclass, replace
from pathlib import Path
from collections.abc import Callable, Mapping
from typing import Any

from .drawing_plan import DrawingDocumentMetadata, DrawingPlan, SymbolProfile
from .service import ExportResult


PlanBuilder = Callable[[str, SymbolProfile], DrawingPlan]
PlanExporter = Callable[[DrawingPlan, Path], ExportResult]
PublicationCommit = Callable[[tuple[ExportResult, ...]], Any]
PublicationCompensation = Callable[[tuple[ExportResult, ...]], None]


@dataclass(frozen=True, slots=True)
class RecoveryFileInspection:
    drawing_type: str
    final_path: Path
    staged_path: Path
    status: str


@dataclass(frozen=True, slots=True)
class RecoveryJournalInspection:
    journal_path: Path
    schema_version: int
    state: str
    export_id: str
    project_id: str
    source_revision: str
    recoverable: bool
    issues: tuple[str, ...]
    files: tuple[RecoveryFileInspection, ...]


class DWGExportWorkflow:
    """Create and publish separate SLD/Control DWG files as one export request."""

    _DRAWING_ORDER = ("sld", "control")

    def __init__(self, plan_builder: PlanBuilder, export_plan: PlanExporter) -> None:
        if not callable(plan_builder) or not callable(export_plan):
            raise TypeError("plan_builder and export_plan must be callable")
        self._plan_builder = plan_builder
        self._export_plan = export_plan

    def execute(
        self,
        *,
        drawing_types: tuple[str, ...],
        symbol_profile: str | SymbolProfile,
        output_directory: str | Path,
        file_stem: str,
        document_metadata: DrawingDocumentMetadata | Mapping[str, DrawingDocumentMetadata] | None = None,
        on_published: PublicationCommit | None = None,
        on_publish_rollback: PublicationCompensation | None = None,
    ) -> tuple[ExportResult, ...]:
        requested = tuple(drawing_types)
        if not requested or len(set(requested)) != len(requested) or any(item not in self._DRAWING_ORDER for item in requested):
            raise ValueError("drawing_types must select SLD, Control, or both without duplicates")
        ordered = tuple(item for item in self._DRAWING_ORDER if item in requested)
        profile = symbol_profile if isinstance(symbol_profile, SymbolProfile) else SymbolProfile(symbol_profile)
        directory = Path(output_directory)
        if not directory.is_dir():
            raise ValueError("output_directory must be an existing directory")
        if not isinstance(file_stem, str) or not file_stem.strip():
            raise ValueError("file_stem must be a non-empty string")
        stem = file_stem.strip()
        if stem in {".", ".."} or re.search(r'[\\/:*?"<>|]', stem):
            raise ValueError("file_stem must be a file-name prefix, not a path")

        targets = {kind: directory / f"{stem}_{kind.upper()}.dwg" for kind in ordered}
        collisions = [str(path) for path in targets.values() if path.exists()]
        if collisions:
            raise FileExistsError("Refusing to overwrite existing DWG output: " + ", ".join(collisions))

        if isinstance(document_metadata, Mapping):
            metadata_by_type = dict(document_metadata)
            if not metadata_by_type or any(kind not in ordered for kind in metadata_by_type):
                raise ValueError("document_metadata mapping must contain only requested drawing types")
            if set(metadata_by_type) != set(ordered):
                raise ValueError("document_metadata mapping must provide metadata for every requested drawing type")
            if any(not isinstance(value, DrawingDocumentMetadata) for value in metadata_by_type.values()):
                raise TypeError("document_metadata mapping values must be DrawingDocumentMetadata")
        elif document_metadata is not None and not isinstance(document_metadata, DrawingDocumentMetadata):
            raise TypeError("document_metadata must be DrawingDocumentMetadata or a drawing-type mapping")
        if on_published is not None and not callable(on_published):
            raise TypeError("on_published must be callable when supplied")
        if on_publish_rollback is not None and not callable(on_publish_rollback):
            raise TypeError("on_publish_rollback must be callable when supplied")

        plans: dict[str, DrawingPlan] = {}
        begin_export = getattr(self._plan_builder, "begin_export", None)
        end_export = getattr(self._plan_builder, "end_export", None)
        if callable(begin_export) != callable(end_export):
            raise TypeError("A stateful plan builder must expose both begin_export() and end_export().")
        if callable(begin_export):
            begin_export(profile)
        try:
            for kind in ordered:
                plan = self._plan_builder(kind, profile)
                if not isinstance(plan, DrawingPlan):
                    raise TypeError(f"plan_builder({kind!r}) must return DrawingPlan")
                if plan.drawing_types != (kind,):
                    raise ValueError(f"{kind.upper()} export requires a separate {kind!r}-only DrawingPlan")
                if plan.symbol_profile is not profile:
                    raise ValueError(f"{kind.upper()} plan symbol profile does not match the export request")
                metadata = metadata_by_type[kind] if isinstance(document_metadata, Mapping) else document_metadata
                if metadata is not None:
                    plan = replace(plan, schema_version=max(plan.schema_version, 2), document_metadata=metadata)
                plans[kind] = plan
        finally:
            if callable(end_export):
                end_export()

        provenance = {(plan.project_id, plan.source_revision) for plan in plans.values()}
        export_ids = {plan.export_id for plan in plans.values()}
        if len(provenance) != 1 or len(export_ids) != 1:
            raise RuntimeError("Combined SLD/Control export snapshots do not share one project, revision and export identity")

        journal_directory = directory / ".gridforge-export-journal"
        pending = self._pending_journal_paths(journal_directory)
        if pending:
            raise RuntimeError(
                "DWG export is blocked by incomplete export-recovery journal(s): "
                + ", ".join(str(path) for path in pending)
                + ". Reconcile these exports before starting another export."
            )

        staged_results: dict[str, ExportResult] = {}
        reserved: list[Path] = []
        with tempfile.TemporaryDirectory(prefix=".gridforge-dwg-", dir=directory) as temp_name:
            staging = Path(temp_name)
            for kind in ordered:
                staged_path = staging / targets[kind].name
                result = self._export_plan(plans[kind], staged_path)
                if not isinstance(result, ExportResult) or result.destination != staged_path:
                    raise TypeError("export_plan must return ExportResult for the exact staged destination")
                if result.export_id is not None and result.export_id != plan.export_id:
                    raise RuntimeError("Export result identity does not match its DrawingPlan")
                if (result.artifact_size is None) != (result.artifact_sha256 is None):
                    raise RuntimeError("Export result artifact size and SHA-256 must be supplied together")
                if staged_path.is_symlink() or not staged_path.is_file():
                    raise RuntimeError("Export plan did not produce a regular staged artifact")
                artifact_size = staged_path.stat().st_size
                artifact_sha256 = self._sha256(staged_path)
                if artifact_size <= 0:
                    raise RuntimeError("Export plan produced an empty staged artifact")
                if result.artifact_size is not None and result.artifact_size != artifact_size:
                    raise RuntimeError("Export result artifact size differs from staged file")
                if result.artifact_sha256 is not None and result.artifact_sha256 != artifact_sha256:
                    raise RuntimeError("Export result artifact digest differs from staged file")
                staged_results[kind] = replace(
                    result, export_id=plan.export_id, document_metadata=plan.document_metadata,
                    artifact_size=artifact_size, artifact_sha256=artifact_sha256,
                )

            journal_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            export_id = next(iter(export_ids))
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", export_id):
                raise ValueError("DrawingPlan export_id is not safe for recovery-journal identity")
            journal_path = journal_directory / f"{export_id}-{uuid4().hex}.json"
            journal = {
                "schema_version": 2,
                "export_id": export_id,
                "project_id": next(iter(provenance))[0],
                "source_revision": next(iter(provenance))[1],
                "created_at_ns": time_ns(),
                "state": "PREPARED",
                "register_commit_required": on_published is not None,
                "register_commit_attempted": False,
                "register_commit_committed": False,
                "register_compensation_attempted": False,
                "register_compensated": False,
                "staging_directory": str(staging.resolve()),
                "output_directory": str(directory.resolve()),
                "files": [
                    {
                        "drawing_type": kind,
                        "staged_name": staged_results[kind].destination.name,
                        "final_name": targets[kind].name,
                        "size": staged_results[kind].artifact_size,
                        "sha256": staged_results[kind].artifact_sha256,
                        "published": False,
                        "result": {
                            "format": staged_results[kind].format,
                            "entity_count": staged_results[kind].entity_count,
                            "backend_id": staged_results[kind].backend_id,
                            "project_id": staged_results[kind].project_id,
                            "source_revision": staged_results[kind].source_revision,
                            "source_kind": staged_results[kind].source_kind,
                            "source_id": staged_results[kind].source_id,
                            "source_document_id": staged_results[kind].source_document_id,
                            "export_id": staged_results[kind].export_id,
                            "artifact_size": staged_results[kind].artifact_size,
                            "artifact_sha256": staged_results[kind].artifact_sha256,
                            "document_metadata": (
                                None if staged_results[kind].document_metadata is None else {
                                    "project_name": staged_results[kind].document_metadata.project_name,
                                    "project_id": staged_results[kind].document_metadata.project_id,
                                    "drawing_number": staged_results[kind].document_metadata.drawing_number,
                                    "title": staged_results[kind].document_metadata.title,
                                    "discipline": staged_results[kind].document_metadata.discipline,
                                    "revision": staged_results[kind].document_metadata.revision,
                                    "status": staged_results[kind].document_metadata.status,
                                    "sheet_size": staged_results[kind].document_metadata.sheet_size,
                                    "scale": staged_results[kind].document_metadata.scale,
                                }
                            ),
                        },
                    }
                    for kind in ordered
                ],
            }
            self._write_journal(journal_path, journal)

            register_commit_attempted = False
            try:
                for index, kind in enumerate(ordered):
                    final_path = targets[kind]
                    # Exclusive creation reserves the name and prevents a
                    # concurrent export from being silently overwritten.
                    with final_path.open("xb"):
                        pass
                    reserved.append(final_path)
                    os.replace(staged_results[kind].destination, final_path)
                    journal["files"][index]["published"] = True
                    self._write_journal(journal_path, journal)

                results = tuple(
                    replace(staged_results[kind], destination=targets[kind])
                    for kind in ordered
                )
                journal["state"] = "FILES_PUBLISHED"
                self._write_journal(journal_path, journal)
                if on_published is not None:
                    # Persist intent before invoking the Application callback.
                    # A crash during the callback is then recoverable as an
                    # explicitly ambiguous register-commit state.
                    journal["state"] = "REGISTER_COMMIT_PENDING"
                    journal["register_commit_attempted"] = True
                    self._write_journal(journal_path, journal)
                    register_commit_attempted = True
                    on_published(results)
                    journal["register_commit_committed"] = True
                    journal["state"] = "REGISTER_COMMITTED"
                    self._write_journal(journal_path, journal)
                journal["state"] = "COMPLETE"
                self._write_journal(journal_path, journal)
            except Exception as publish_error:
                # Once the commit callback returned successfully, files may
                # be referenced by the authoritative Drawing Register. Never
                # delete them unless the caller confirms an exact compensating
                # Application operation.
                if register_commit_attempted:
                    compensation_error: Exception | None = None
                    if on_publish_rollback is not None:
                        try:
                            on_publish_rollback(results)
                        except Exception as exc:
                            compensation_error = exc
                    else:
                        compensation_error = RuntimeError(
                            "No confirmed Drawing Register compensation callback is available."
                        )
                    if compensation_error is not None:
                        journal["state"] = "RECOVERY_REQUIRED"
                        journal["register_compensation_error"] = str(compensation_error)
                        journal["publish_error"] = str(publish_error)
                        try:
                            self._write_journal(journal_path, journal)
                        except OSError:
                            pass
                        raise RuntimeError(
                            "DWG files were retained because Drawing Register compensation "
                            f"could not be confirmed; reconcile recovery journal {journal_path}: "
                            f"{compensation_error}"
                        ) from publish_error

                rollback_errors: list[tuple[Path, OSError]] = []
                for final_path in reversed(reserved):
                    try:
                        final_path.unlink(missing_ok=True)
                    except OSError as rollback_error:
                        rollback_errors.append((final_path, rollback_error))
                if rollback_errors:
                    journal["state"] = "RECOVERY_REQUIRED"
                    journal["rollback_errors"] = [
                        {"path": str(path), "error": str(error)}
                        for path, error in rollback_errors
                    ]
                    try:
                        self._write_journal(journal_path, journal)
                    except OSError:
                        pass
                    details = "; ".join(
                        f"{path}: {error}" for path, error in rollback_errors
                    )
                    raise RuntimeError(
                        "DWG publication failed and file compensation was incomplete: "
                        + details + f"; recovery journal: {journal_path}"
                    ) from publish_error
                try:
                    journal_path.unlink(missing_ok=True)
                except OSError as cleanup_error:
                    raise RuntimeError(
                        f"DWG files were compensated, but recovery journal cleanup failed: {journal_path}: {cleanup_error}"
                    ) from publish_error
                raise

        return tuple(
            replace(staged_results[kind], destination=targets[kind])
            for kind in ordered
        )

    @staticmethod
    def inspect_recovery(output_directory: str | Path) -> tuple[RecoveryJournalInspection, ...]:
        """Inspect export journals without changing files or Drawing Register state."""
        directory = Path(output_directory).resolve()
        if not directory.is_dir():
            raise ValueError("output_directory must be an existing directory")
        journal_directory = directory / ".gridforge-export-journal"
        if not journal_directory.exists():
            return ()
        if not journal_directory.is_dir() or journal_directory.is_symlink():
            raise RuntimeError(f"DWG recovery journal path is not a safe directory: {journal_directory}")

        inspections: list[RecoveryJournalInspection] = []
        for journal_path in sorted(journal_directory.glob("*.json")):
            if journal_path.is_symlink() or not journal_path.is_file():
                inspections.append(RecoveryJournalInspection(
                    journal_path, 0, "UNSAFE", "", "", "", False,
                    ("Journal path is not a regular file.",), (),
                ))
                continue
            try:
                record = json.loads(journal_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                inspections.append(RecoveryJournalInspection(
                    journal_path, 0, "INVALID", "", "", "", False,
                    (f"Cannot read journal: {exc}",), (),
                ))
                continue
            if not isinstance(record, dict):
                inspections.append(RecoveryJournalInspection(
                    journal_path, 0, "INVALID", "", "", "", False,
                    ("Journal root must be an object.",), (),
                ))
                continue
            version = record.get("schema_version")
            state = str(record.get("state", "INVALID"))
            export_id = str(record.get("export_id", ""))
            project_id = str(record.get("project_id", ""))
            source_revision = str(record.get("source_revision", ""))
            if version != 2:
                inspections.append(RecoveryJournalInspection(
                    journal_path, int(version) if isinstance(version, int) and not isinstance(version, bool) else 0,
                    state, export_id, project_id, source_revision, False,
                    ("This journal predates recoverable result provenance; manual reconciliation is required.",), (),
                ))
                continue
            issues: list[str] = []
            inspected_files: list[RecoveryFileInspection] = []
            try:
                output, staging, entries = DWGExportWorkflow._validated_recovery_paths(journal_path, record)
                for entry, final_path, staged_path in entries:
                    expected_size = entry["size"]
                    expected_digest = entry["sha256"]
                    final_exists, staged_exists = final_path.exists(), staged_path.exists()
                    final_ok = DWGExportWorkflow._matches_file(final_path, expected_size, expected_digest)
                    staged_ok = DWGExportWorkflow._matches_file(staged_path, expected_size, expected_digest)
                    if final_exists and not final_ok:
                        status = "HASH_OR_TYPE_MISMATCH"
                        issues.append(f"{entry['drawing_type']}: published output does not match journal size/hash.")
                    elif staged_exists and not staged_ok:
                        status = "HASH_OR_TYPE_MISMATCH"
                        issues.append(f"{entry['drawing_type']}: staged output does not match journal size/hash.")
                    elif final_ok:
                        status = "PUBLISHED_VERIFIED"
                    elif staged_ok:
                        status = "STAGED_VERIFIED"
                    else:
                        status = "MISSING"
                        issues.append(f"{entry['drawing_type']}: neither staged nor published file exists.")
                    inspected_files.append(RecoveryFileInspection(
                        entry["drawing_type"], final_path, staged_path, status,
                    ))
                if state not in {"PREPARED", "FILES_PUBLISHED", "REGISTER_COMMIT_PENDING",
                                 "REGISTER_COMMITTED", "RECOVERY_REQUIRED", "COMPLETE", "ROLLED_BACK"}:
                    issues.append(f"Unsupported journal state: {state}.")
                if record.get("output_directory") != str(output):
                    issues.append("Journal output-directory identity does not match its containing directory.")
            except (KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
                issues.append(f"Journal structure/path validation failed: {exc}")
            recoverable = not issues and state not in {"COMPLETE", "ROLLED_BACK"}
            inspections.append(RecoveryJournalInspection(
                journal_path, 2, state, export_id, project_id, source_revision,
                recoverable, tuple(issues), tuple(inspected_files),
            ))
        return tuple(inspections)

    @staticmethod
    def recover_journal(
        journal_path: str | Path,
        *,
        action: str,
        on_published: PublicationCommit | None = None,
        on_publish_rollback: PublicationCompensation | None = None,
    ) -> tuple[ExportResult, ...]:
        """Explicitly complete or roll back one v2 journal after provenance checks.

        Application callbacks used here must be idempotent by export identity.
        A REGISTER_COMMIT_PENDING journal is ambiguous after a crash, so completing
        it deliberately replays the commit callback; rollback similarly replays
        compensation when a prior compensation attempt may have been interrupted.
        """
        if action not in {"complete", "rollback"}:
            raise ValueError("action must be 'complete' or 'rollback'")
        path = Path(journal_path)
        record = DWGExportWorkflow._read_recovery_record(path)
        output, staging, entries = DWGExportWorkflow._validated_recovery_paths(path, record)
        state = record["state"]
        if state in {"COMPLETE", "ROLLED_BACK"}:
            raise RuntimeError(
                f"Recovery journal is terminal ({state}); terminal journals cannot be replayed."
            )
        results = DWGExportWorkflow._recovery_results(entries, record.get("export_id"))
        register_attempted = record["register_commit_attempted"]
        register_committed = record["register_commit_committed"]

        if action == "complete":
            if record["register_compensated"]:
                raise RuntimeError(
                    "Drawing Register compensation has already completed; this journal can only be rolled back."
                )
            if record.get("register_commit_required") and not register_committed and on_published is None:
                raise RuntimeError(
                    "Drawing Register reconciliation is required. Supply the idempotent on_published callback."
                )
            # Preflight every artifact before moving any file.
            for entry, final_path, staged_path in entries:
                size, digest = entry["size"], entry["sha256"]
                if final_path.exists():
                    DWGExportWorkflow._require_matching_file(final_path, size, digest)
                elif staged_path.exists():
                    DWGExportWorkflow._require_matching_file(staged_path, size, digest)
                else:
                    raise RuntimeError(
                        f"Cannot complete {entry['drawing_type']}: staged and final files are missing."
                    )
            for entry, final_path, staged_path in entries:
                if not final_path.exists():
                    os.replace(staged_path, final_path)
                    DWGExportWorkflow._require_matching_file(final_path, entry["size"], entry["sha256"])
                entry["published"] = True
            record["state"] = "FILES_PUBLISHED"
            DWGExportWorkflow._write_journal(path, record)

            if record.get("register_commit_required") and not register_committed:
                record["register_commit_attempted"] = True
                record["state"] = "REGISTER_COMMIT_PENDING"
                DWGExportWorkflow._write_journal(path, record)
                try:
                    on_published(results)
                except Exception as exc:
                    record["state"] = "RECOVERY_REQUIRED"
                    record["register_commit_error"] = str(exc)
                    DWGExportWorkflow._write_journal(path, record)
                    raise RuntimeError(
                        "Drawing Register reconciliation remains ambiguous; journal retained for explicit retry."
                    ) from exc
                record["register_commit_committed"] = True
                record["state"] = "REGISTER_COMMITTED"
                DWGExportWorkflow._write_journal(path, record)

            DWGExportWorkflow._cleanup_verified_staging(staging, entries)
            record["state"] = "COMPLETE"
            DWGExportWorkflow._write_journal(path, record)
            return results

        # Preflight all artifacts before invoking compensation or deleting files.
        for entry, final_path, staged_path in entries:
            for candidate in (final_path, staged_path):
                if candidate.exists():
                    DWGExportWorkflow._require_matching_file(candidate, entry["size"], entry["sha256"])
        if register_attempted and not record["register_compensated"] and on_publish_rollback is None:
            raise RuntimeError(
                "Drawing Register compensation is required before rollback; supply the idempotent callback."
            )
        if register_attempted and not record["register_compensated"]:
            record["register_compensation_attempted"] = True
            DWGExportWorkflow._write_journal(path, record)
            try:
                on_publish_rollback(results)
            except Exception as exc:
                record["state"] = "RECOVERY_REQUIRED"
                record["register_compensation_error"] = str(exc)
                DWGExportWorkflow._write_journal(path, record)
                raise RuntimeError(
                    "Drawing Register compensation was not confirmed; published files were retained."
                ) from exc
            record["register_compensated"] = True
            record["register_commit_committed"] = False
            # Persist the compensation boundary before deleting any published
            # artifact. A restart can resume rollback without replaying a
            # commit from the previous REGISTER_COMMIT_PENDING state.
            record["state"] = "RECOVERY_REQUIRED"
            DWGExportWorkflow._write_journal(path, record)

        for entry, final_path, staged_path in entries:
            size, digest = entry["size"], entry["sha256"]
            for candidate in (final_path, staged_path):
                if candidate.exists():
                    DWGExportWorkflow._require_matching_file(candidate, size, digest)
                    candidate.unlink()
        record["state"] = "ROLLED_BACK"
        DWGExportWorkflow._write_journal(path, record)
        DWGExportWorkflow._cleanup_empty_staging(staging)
        return results

    @staticmethod
    def _read_recovery_record(path: Path) -> dict[str, Any]:
        if path.is_symlink() or not path.is_file():
            raise RuntimeError(f"Recovery journal must be a regular, non-symlink file: {path}")
        if path.parent.name != ".gridforge-export-journal" or path.suffix != ".json":
            raise ValueError("journal_path must identify a JSON file in .gridforge-export-journal")
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Cannot read recovery journal {path}: {exc}") from exc
        if not isinstance(record, dict) or record.get("schema_version") != 2:
            raise RuntimeError("Only schema-version-2 journals support automated recovery; reconcile older journals manually.")
        return record

    @staticmethod
    def _validated_recovery_paths(
        journal_path: Path, record: dict[str, Any],
    ) -> tuple[Path, Path, list[tuple[dict[str, Any], Path, Path]]]:
        journal_dir = journal_path.parent.resolve()
        output = journal_dir.parent.resolve()
        if journal_dir.name != ".gridforge-export-journal":
            raise ValueError("Invalid journal directory.")
        recorded_output = record.get("output_directory")
        if not isinstance(recorded_output, str) or Path(recorded_output).resolve() != output:
            raise ValueError("Journal output-directory identity mismatch.")
        staging_value = record.get("staging_directory")
        if not isinstance(staging_value, str):
            raise ValueError("Journal staging_directory is missing.")
        staging = Path(staging_value)
        if staging.parent.resolve() != output or not staging.name.startswith(".gridforge-dwg-"):
            raise ValueError("Staging directory is outside the export directory or has an invalid name.")
        export_id = record.get("export_id")
        project_id = record.get("project_id")
        source_revision = record.get("source_revision")
        if not isinstance(export_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", export_id):
            raise ValueError("Journal export_id is invalid.")
        if not isinstance(project_id, str) or not project_id or not isinstance(source_revision, str) or not source_revision:
            raise ValueError("Journal project/revision provenance is invalid.")
        for flag in ("register_commit_required", "register_commit_attempted",
                     "register_commit_committed", "register_compensation_attempted",
                     "register_compensated"):
            if not isinstance(record.get(flag), bool):
                raise ValueError(f"Journal {flag} flag is invalid.")
        state = record.get("state")
        allowed_states = {
            "PREPARED", "FILES_PUBLISHED", "REGISTER_COMMIT_PENDING",
            "REGISTER_COMMITTED", "RECOVERY_REQUIRED", "COMPLETE", "ROLLED_BACK",
        }
        if state not in allowed_states:
            raise ValueError(f"Journal state is unsupported: {state!r}.")
        register_required = record["register_commit_required"]
        register_attempted = record["register_commit_attempted"]
        register_committed = record["register_commit_committed"]
        compensation_attempted = record["register_compensation_attempted"]
        compensated = record["register_compensated"]
        if register_attempted and not register_required:
            raise ValueError("Journal records a Drawing Register attempt when no commit was required.")
        if register_committed and not register_attempted:
            raise ValueError("Journal cannot be committed before a commit attempt.")
        if compensation_attempted and not register_attempted:
            raise ValueError("Journal cannot compensate a Drawing Register commit that was never attempted.")
        if compensated and not compensation_attempted:
            raise ValueError("Journal records completed compensation without a compensation attempt.")
        if register_committed and compensated:
            raise ValueError("Journal cannot be both committed and compensated.")
        if state in {"REGISTER_COMMIT_PENDING", "REGISTER_COMMITTED"} and not (
            register_required and register_attempted
        ):
            raise ValueError(f"{state} requires an attempted Drawing Register commit.")
        if state == "REGISTER_COMMITTED" and not register_committed:
            raise ValueError("REGISTER_COMMITTED state requires a confirmed commit.")
        if state == "PREPARED" and (register_attempted or register_committed or compensation_attempted or compensated):
            raise ValueError("PREPARED journal cannot contain Drawing Register activity.")
        if state == "FILES_PUBLISHED" and (register_attempted or register_committed or compensation_attempted or compensated):
            raise ValueError("FILES_PUBLISHED journal cannot contain Drawing Register activity.")
        if state == "COMPLETE" and register_required != register_committed:
            raise ValueError("COMPLETE journal must have its required Drawing Register commit confirmed.")
        if state == "ROLLED_BACK" and register_attempted and not compensated:
            raise ValueError("ROLLED_BACK journal requires confirmed Drawing Register compensation.")
        if state == "ROLLED_BACK" and not register_attempted and (compensation_attempted or compensated):
            raise ValueError("ROLLED_BACK journal has inconsistent compensation flags.")

        files = record.get("files")
        if not isinstance(files, list) or not files or len(files) > len(DWGExportWorkflow._DRAWING_ORDER):
            raise ValueError("Journal files must contain one or two drawing entries.")
        entries: list[tuple[dict[str, Any], Path, Path]] = []
        seen_final: set[str] = set()
        seen_staged: set[str] = set()
        seen_kinds: set[str] = set()
        for entry in files:
            if not isinstance(entry, dict):
                raise ValueError("Journal file entry must be an object.")
            kind = entry.get("drawing_type")
            if not isinstance(entry.get("published"), bool):
                raise ValueError("Journal published flag must be Boolean.")
            final_name, staged_name = entry.get("final_name"), entry.get("staged_name")
            if kind not in DWGExportWorkflow._DRAWING_ORDER or kind in seen_kinds:
                raise ValueError("Journal contains an unsupported or duplicate drawing type.")
            seen_kinds.add(kind)
            for name in (final_name, staged_name):
                if not isinstance(name, str) or not name or Path(name).name != name or name in {".", ".."}:
                    raise ValueError("Journal contains an unsafe file name.")
            if final_name in seen_final or staged_name in seen_staged:
                raise ValueError("Journal contains duplicate output or staging names.")
            if final_name != f"{export_id}_{kind.upper()}.dwg" and not final_name.endswith(f"_{kind.upper()}.dwg"):
                raise ValueError("Journal final output name does not match its drawing type.")
            seen_final.add(final_name)
            seen_staged.add(staged_name)
            size, digest = entry.get("size"), entry.get("sha256")
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise ValueError("Journal file size is invalid.")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("Journal SHA-256 is invalid.")
            result = entry.get("result")
            required = {"format", "entity_count", "backend_id", "project_id", "source_revision",
                        "source_kind", "source_id", "source_document_id"}
            if not isinstance(result, dict) or not required.issubset(result):
                raise ValueError("Journal export-result provenance is incomplete.")
            if isinstance(result["entity_count"], bool) or not isinstance(result["entity_count"], int) or result["entity_count"] < 0:
                raise ValueError("Journal entity_count is invalid.")
            if not isinstance(result["format"], str) or result["format"].lower().lstrip(".") != "dwg":
                raise ValueError("Journal format is invalid.")
            if not isinstance(result["backend_id"], str) or not result["backend_id"]:
                raise ValueError("Journal backend identity is invalid.")
            if result["project_id"] != project_id or result["source_revision"] != source_revision:
                raise ValueError("Per-file result provenance does not match journal project/revision.")
            if "export_id" in result and result["export_id"] != export_id:
                raise ValueError("Per-file result export identity does not match journal export_id.")
            for optional_field in ("source_kind", "source_id", "source_document_id"):
                value = result[optional_field]
                if value is not None and (not isinstance(value, str) or not value):
                    raise ValueError(f"Journal {optional_field} provenance is invalid.")
            artifact_size = result.get("artifact_size")
            artifact_sha256 = result.get("artifact_sha256")
            if (artifact_size is None) != (artifact_sha256 is None):
                raise ValueError("Journal artifact size and SHA-256 must be supplied together.")
            if artifact_size is not None and (
                isinstance(artifact_size, bool) or not isinstance(artifact_size, int)
                or artifact_size != size or artifact_sha256 != digest
            ):
                raise ValueError("Journal result artifact integrity does not match its file record.")
            metadata_value = result.get("document_metadata")
            if metadata_value is not None:
                metadata_fields = {
                    "project_name", "project_id", "drawing_number", "title", "discipline",
                    "revision", "status", "sheet_size", "scale",
                }
                if not isinstance(metadata_value, dict) or set(metadata_value) != metadata_fields:
                    raise ValueError("Journal drawing document metadata is incomplete or has unsupported fields.")
                try:
                    metadata_snapshot = DrawingDocumentMetadata(**metadata_value)
                except (TypeError, ValueError) as exc:
                    raise ValueError("Journal drawing document metadata is invalid.") from exc
                if metadata_snapshot.project_id != project_id:
                    raise ValueError("Journal drawing metadata project identity does not match export project.")
            entries.append((entry, output / final_name, staging / staged_name))
        if state in {
            "FILES_PUBLISHED", "REGISTER_COMMIT_PENDING", "REGISTER_COMMITTED", "COMPLETE",
        } and not all(entry["published"] for entry, _, _ in entries):
            raise ValueError(f"{state} journal must mark every drawing as published.")
        if state == "PREPARED" and any(entry["published"] for entry, _, _ in entries):
            raise ValueError("PREPARED journal cannot mark a drawing as published.")
        if staging.exists() and (staging.is_symlink() or not staging.is_dir()):
            raise ValueError("Staging path is not a safe directory.")
        return output, staging, entries

    @staticmethod
    def _matches_file(path: Path, size: int, digest: str) -> bool:
        if not path.exists():
            return False
        if path.is_symlink() or not path.is_file():
            return False
        try:
            return path.stat().st_size == size and DWGExportWorkflow._sha256(path) == digest
        except OSError:
            return False

    @staticmethod
    def _require_matching_file(path: Path, size: int, digest: str) -> None:
        if not DWGExportWorkflow._matches_file(path, size, digest):
            raise RuntimeError(f"Recovery refused to alter a missing, unsafe or mismatched file: {path}")

    @staticmethod
    def _recovery_results(
        entries: list[tuple[dict[str, Any], Path, Path]],
        journal_export_id: str | None = None,
    ) -> tuple[ExportResult, ...]:
        results: list[ExportResult] = []
        for entry, final_path, _ in entries:
            metadata = entry["result"]
            results.append(ExportResult(
                destination=final_path,
                format=metadata["format"],
                entity_count=metadata["entity_count"],
                backend_id=metadata["backend_id"],
                project_id=metadata["project_id"],
                source_revision=metadata["source_revision"],
                source_kind=metadata["source_kind"],
                source_id=metadata["source_id"],
                source_document_id=metadata["source_document_id"],
                export_id=metadata.get("export_id", journal_export_id),
                document_metadata=(
                    DrawingDocumentMetadata(**metadata["document_metadata"])
                    if metadata.get("document_metadata") is not None else None
                ),
                artifact_size=metadata.get("artifact_size"),
                artifact_sha256=metadata.get("artifact_sha256"),
            ))
        return tuple(results)

    @staticmethod
    def _cleanup_verified_staging(
        staging: Path, entries: list[tuple[dict[str, Any], Path, Path]],
    ) -> None:
        for entry, _, staged_path in entries:
            if staged_path.exists():
                DWGExportWorkflow._require_matching_file(staged_path, entry["size"], entry["sha256"])
                staged_path.unlink()
        DWGExportWorkflow._cleanup_empty_staging(staging)

    @staticmethod
    def _cleanup_empty_staging(staging: Path) -> None:
        try:
            staging.rmdir()
        except OSError:
            # Unknown artifacts are intentionally retained for operator review.
            pass

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _pending_journal_paths(journal_directory: Path) -> tuple[Path, ...]:
        if not journal_directory.exists():
            return ()
        if not journal_directory.is_dir() or journal_directory.is_symlink():
            raise RuntimeError(f"DWG recovery journal path is not a safe directory: {journal_directory}")
        pending: list[Path] = []
        for path in sorted(journal_directory.glob("*.json")):
            if path.is_symlink() or not path.is_file():
                raise RuntimeError(f"Cannot safely inspect non-regular DWG recovery journal: {path}")
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"Cannot safely inspect DWG recovery journal {path}: {exc}") from exc
            if not isinstance(record, dict) or record.get("schema_version") not in {1, 2}:
                raise RuntimeError(f"Unsupported or invalid DWG recovery journal: {path}")
            if record.get("state") not in {"COMPLETE", "ROLLED_BACK"}:
                pending.append(path)
        return tuple(pending)

    @staticmethod
    def _write_journal(path: Path, record: dict[str, Any]) -> None:
        """Durably replace one journal record before advancing publication."""
        temporary_path: Path | None = None
        try:
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
            )
            temporary_path = Path(temporary_name)
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
                json.dump(record, stream, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, path)
            temporary_path = None
            # Directory fsync is supported on POSIX; Windows does not expose
            # the same directory-handle contract through os.open.
            if os.name == "posix":
                directory_fd = os.open(path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)


__all__ = ["DWGExportWorkflow", "RecoveryFileInspection", "RecoveryJournalInspection"]
