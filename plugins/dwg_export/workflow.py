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
from dataclasses import replace
from pathlib import Path
from collections.abc import Callable
from typing import Any

from .drawing_plan import DrawingDocumentMetadata, DrawingPlan, SymbolProfile
from .service import ExportResult


PlanBuilder = Callable[[str, SymbolProfile], DrawingPlan]
PlanExporter = Callable[[DrawingPlan, Path], ExportResult]
PublicationCommit = Callable[[tuple[ExportResult, ...]], Any]
PublicationCompensation = Callable[[tuple[ExportResult, ...]], None]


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
        document_metadata: DrawingDocumentMetadata | None = None,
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

        if document_metadata is not None and not isinstance(document_metadata, DrawingDocumentMetadata):
            raise TypeError("document_metadata must be DrawingDocumentMetadata")
        if on_published is not None and not callable(on_published):
            raise TypeError("on_published must be callable when supplied")
        if on_publish_rollback is not None and not callable(on_publish_rollback):
            raise TypeError("on_publish_rollback must be callable when supplied")

        plans: dict[str, DrawingPlan] = {}
        for kind in ordered:
            plan = self._plan_builder(kind, profile)
            if not isinstance(plan, DrawingPlan):
                raise TypeError(f"plan_builder({kind!r}) must return DrawingPlan")
            if plan.drawing_types != (kind,):
                raise ValueError(f"{kind.upper()} export requires a separate {kind!r}-only DrawingPlan")
            if plan.symbol_profile is not profile:
                raise ValueError(f"{kind.upper()} plan symbol profile does not match the export request")
            if document_metadata is not None:
                plan = replace(plan, schema_version=2, document_metadata=document_metadata)
            plans[kind] = plan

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
                staged_results[kind] = result

            journal_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            export_id = next(iter(export_ids))
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", export_id):
                raise ValueError("DrawingPlan export_id is not safe for recovery-journal identity")
            journal_path = journal_directory / f"{export_id}-{uuid4().hex}.json"
            journal = {
                "schema_version": 1,
                "export_id": export_id,
                "project_id": next(iter(provenance))[0],
                "source_revision": next(iter(provenance))[1],
                "created_at_ns": time_ns(),
                "state": "PREPARED",
                "register_commit_required": on_published is not None,
                "staging_directory": str(staging.resolve()),
                "output_directory": str(directory.resolve()),
                "files": [
                    {
                        "drawing_type": kind,
                        "staged_name": staged_results[kind].destination.name,
                        "final_name": targets[kind].name,
                        "size": staged_results[kind].destination.stat().st_size,
                        "sha256": self._sha256(staged_results[kind].destination),
                        "published": False,
                    }
                    for kind in ordered
                ],
            }
            self._write_journal(journal_path, journal)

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
                    self._write_journal(journal_path, journal)
                    on_published(results)
                    journal["state"] = "REGISTER_COMMITTED"
                    self._write_journal(journal_path, journal)
                journal["state"] = "COMPLETE"
                self._write_journal(journal_path, journal)
            except Exception as publish_error:
                # Once the commit callback returned successfully, files may
                # be referenced by the authoritative Drawing Register. Never
                # delete them unless the caller confirms an exact compensating
                # Application operation.
                if on_published is not None and journal.get("state") in {
                    "REGISTER_COMMITTED", "REGISTER_COMMIT_PENDING"
                }:
                    compensation_error: Exception | None = None
                    if on_publish_rollback is not None and journal.get("state") == "REGISTER_COMMITTED":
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
        if not journal_directory.is_dir():
            raise RuntimeError(f"DWG recovery journal path is not a directory: {journal_directory}")
        pending: list[Path] = []
        for path in sorted(journal_directory.glob("*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"Cannot safely inspect DWG recovery journal {path}: {exc}") from exc
            if not isinstance(record, dict) or record.get("schema_version") != 1:
                raise RuntimeError(f"Unsupported or invalid DWG recovery journal: {path}")
            if record.get("state") != "COMPLETE":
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


__all__ = ["DWGExportWorkflow"]
