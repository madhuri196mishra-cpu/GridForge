"""Validated multi-drawing export orchestration for the DWG plugin.

The workflow accepts immutable plan builders and the plugin-owned exporter.
It has no UI, Qt, Core, or project-mutation dependencies. Each drawing is
built independently and all requested drawings are staged before publication.
"""
from __future__ import annotations

import os
import re
import tempfile
from dataclasses import replace
from pathlib import Path
from collections.abc import Callable
from typing import Any

from .drawing_plan import DrawingDocumentMetadata, DrawingPlan, SymbolProfile
from .service import ExportResult


PlanBuilder = Callable[[str, SymbolProfile], DrawingPlan]
PlanExporter = Callable[[DrawingPlan, Path], ExportResult]
PublicationCommit = Callable[[tuple[ExportResult, ...]], Any]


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
        if len(provenance) != 1:
            raise RuntimeError("Combined SLD/Control export snapshots do not share one project and revision")

        staged_results: dict[str, ExportResult] = {}
        published: list[Path] = []
        reserved: list[Path] = []
        with tempfile.TemporaryDirectory(prefix=".gridforge-dwg-", dir=directory) as temp_name:
            staging = Path(temp_name)
            for kind in ordered:
                staged_path = staging / targets[kind].name
                result = self._export_plan(plans[kind], staged_path)
                if not isinstance(result, ExportResult) or result.destination != staged_path:
                    raise TypeError("export_plan must return ExportResult for the exact staged destination")
                staged_results[kind] = result

            try:
                for kind in ordered:
                    final_path = targets[kind]
                    # Exclusive creation reserves the name and prevents a
                    # concurrent export from being silently overwritten.
                    with final_path.open("xb"):
                        pass
                    reserved.append(final_path)
                    os.replace(staged_results[kind].destination, final_path)
                    published.append(final_path)

                results = tuple(
                    replace(staged_results[kind], destination=targets[kind])
                    for kind in ordered
                )
                # The caller commits the project Drawing Register only after
                # every requested file is published. A failed Application
                # command compensates by removing every file this workflow
                # reserved, keeping file publication and register state aligned.
                if on_published is not None:
                    on_published(results)
            except Exception as publish_error:
                rollback_errors: list[tuple[Path, OSError]] = []
                for final_path in reversed(reserved):
                    try:
                        final_path.unlink(missing_ok=True)
                    except OSError as rollback_error:
                        rollback_errors.append((final_path, rollback_error))
                if rollback_errors:
                    details = "; ".join(
                        f"{path}: {error}" for path, error in rollback_errors
                    )
                    raise RuntimeError(
                        "DWG publication failed and file compensation was incomplete: "
                        + details
                    ) from publish_error
                raise

        return tuple(
            replace(staged_results[kind], destination=targets[kind])
            for kind in ordered
        )


__all__ = ["DWGExportWorkflow"]
