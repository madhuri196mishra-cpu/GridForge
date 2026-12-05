"""Canonical UI action registration for the optional DWG export workflow.

The UI composition root calls this once before MenuPlugin.initialize(). The
callback is supplied by the UI owner, keeping Qt widgets out of the export
plugin and keeping all menu/command routing in UIActionRouter.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from ui.core.action_definition import ActionDefinition
from ui.core.action_router import UIActionRouter
from ui.core.qt import QWidget
from ui.plugins.dwg_export_dialog import DWGExportDialog, DWGExportRequest


DWG_EXPORT_ACTION_ID = "tool.dwg_export.open"


def register_dwg_export_action(
    router: UIActionRouter,
    open_export_dialog: Callable[[], Any],
) -> str:
    """Register the CAD/DWG Export entry in the canonical Tools menu.

    MenuPlugin discovers registered tool-prefixed definitions and creates the
    corresponding menu entry. The supplied callback must open a presentation
    dialog; it must not mutate Core or bypass Application-owned export services.
    """
    if not isinstance(router, UIActionRouter):
        raise TypeError("router must be a UIActionRouter")
    if not callable(open_export_dialog):
        raise TypeError("open_export_dialog must be callable")
    definition = ActionDefinition(
        action_id=DWG_EXPORT_ACTION_ID,
        title="CAD / DWG Export…",
        description=(
            "Export the active electrical project as separate SLD and Control CAD drawings."
        ),
        category="CAD Export",
        scope="global",
        metadata={
            "editor_type": "global",
            "plugin_id": "gridforge.plugin.dwg_export",
            "workflow": "cad_export",
        },
    )
    router.register_definition(definition, open_export_dialog)
    return DWG_EXPORT_ACTION_ID


def create_dwg_export_dialog_handler(
    on_export: Callable[[DWGExportRequest], Any],
    *,
    parent: QWidget | None = None,
    application: object | None = None,
) -> Callable[[], Any]:
    """Create the menu callback around the Application-backed Drawing Manager."""
    if not callable(on_export):
        raise TypeError("on_export must be callable")

    def open_dialog() -> Any:
        dialog = DWGExportDialog(on_export, application=application, parent=parent)
        return dialog.exec()

    return open_dialog


def _drawing_register_commit(application: object, request: DWGExportRequest) -> Callable[[tuple[Any, ...]], None]:
    """Prepare a guarded Application mutation to run inside file publication."""
    from core.application.drawing_register import DrawingRevision

    metadata = request.document_metadata
    if metadata is None:
        raise ValueError("Project-linked Drawing Manager metadata is required.")
    if len(request.drawing_types) != 1:
        raise ValueError("A single Drawing Register record must correspond to exactly one drawing type.")
    register = getattr(application, "drawing_register", None)
    if register is None or register.project_id != metadata.project_id:
        raise RuntimeError("The active project's Drawing Register is unavailable or out of scope.")

    drawing_type = "SLD" if request.drawing_types[0] == "sld" else "CONTROL"
    normalized_number = " ".join(metadata.drawing_number.split()).casefold()
    existing = next(
        (item for item in register.records
         if " ".join(item.drawing_number.split()).casefold() == normalized_number),
        None,
    )
    register_status = {
        "Preliminary": "DRAFT",
        "For Review": "FOR_REVIEW",
        "Approved": "ISSUED",
        "As Built": "ISSUED",
    }[metadata.status]
    revision = DrawingRevision(
        revision=metadata.revision,
        title=metadata.title,
        discipline=metadata.discipline,
        status=register_status,
        sheet_size=metadata.sheet_size,
        scale=metadata.scale,
    )

    def commit(_published_results: tuple[Any, ...]) -> None:
        # Re-read immediately before the command to catch a concurrent edit
        # made while the CAD backend was staging and publishing the files.
        current = getattr(application, "drawing_register", None)
        if current is None or current.project_id != metadata.project_id:
            raise RuntimeError("The active project's Drawing Register changed during export.")
        current_existing = next(
            (item for item in current.records
             if " ".join(item.drawing_number.split()).casefold() == normalized_number),
            None,
        )
        if current_existing is not None:
            if current_existing.drawing_type != drawing_type:
                raise ValueError(
                    f"Drawing number {metadata.drawing_number!r} is already assigned "
                    f"to {current_existing.drawing_type}; drawing numbers are project-unique."
                )
            if metadata.revision.casefold() in {
                item.revision.casefold() for item in current_existing.revisions
            }:
                raise ValueError(
                    f"Revision {metadata.revision!r} already exists for this drawing."
                )
            application.append_drawing_revision(current_existing.drawing_id, revision)
        else:
            application.create_drawing_record(
                drawing_id=str(uuid4()),
                drawing_type=drawing_type,
                drawing_number=metadata.drawing_number,
                initial_revision=revision,
            )

    # Fail before expensive CAD staging for known conflicts. The callback
    # repeats the check after publication to close the staging-time race.
    if existing is not None:
        if existing.drawing_type != drawing_type:
            raise ValueError(
                f"Drawing number {metadata.drawing_number!r} is already assigned "
                f"to {existing.drawing_type}; drawing numbers are project-unique."
            )
        if metadata.revision.casefold() in {
            item.revision.casefold() for item in existing.revisions
        }:
            raise ValueError(f"Revision {metadata.revision!r} already exists for this drawing.")
    return commit


def execute_dwg_export_request(
    workflow: Any,
    request: DWGExportRequest,
    *,
    application: object | None = None,
) -> Any:
    """Export files and commit their Drawing Register record as one compensated operation."""
    if not isinstance(request, DWGExportRequest):
        raise TypeError("request must be a DWGExportRequest")
    execute = getattr(workflow, "execute", None)
    if not callable(execute):
        raise TypeError("workflow must expose execute()")
    arguments = {
        "drawing_types": request.drawing_types,
        "symbol_profile": request.symbol_profile,
        "output_directory": request.output_directory,
        "file_stem": request.file_stem,
    }
    if request.document_metadata is not None:
        arguments["document_metadata"] = request.document_metadata
    if request.document_metadata is not None:
        if application is None:
            raise RuntimeError("The active Application is required to commit the Drawing Register.")
        arguments["on_published"] = _drawing_register_commit(application, request)
    return execute(**arguments)


def create_dwg_export_workflow_handler(
    workflow: Any,
    *,
    parent: QWidget | None = None,
    application: object | None = None,
) -> Callable[[], Any]:
    """Bind the plugin workflow and active Application to the Drawing Manager."""
    if not callable(getattr(workflow, "execute", None)):
        raise TypeError("workflow must expose execute()")

    def on_export(request: DWGExportRequest) -> Any:
        return execute_dwg_export_request(workflow, request, application=application)

    return create_dwg_export_dialog_handler(on_export, parent=parent, application=application)


def register_dwg_export_workflow_action(
    router: UIActionRouter,
    workflow: Any,
    *,
    parent: QWidget | None = None,
    application: object | None = None,
) -> str:
    """Register the menu action and bind it to the active Application project."""
    handler = create_dwg_export_workflow_handler(workflow, parent=parent, application=application)
    return register_dwg_export_action(router, handler)


__all__ = [
    "DWG_EXPORT_ACTION_ID",
    "create_dwg_export_dialog_handler",
    "create_dwg_export_workflow_handler",
    "execute_dwg_export_request",
    "register_dwg_export_action",
    "register_dwg_export_workflow_action",
]
