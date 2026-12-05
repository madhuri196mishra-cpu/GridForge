"""Canonical UI action registration for the optional DWG export workflow.

The UI composition root calls this once before MenuPlugin.initialize(). The
callback is supplied by the UI owner, keeping Qt widgets out of the export
plugin and keeping all menu/command routing in UIActionRouter.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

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


def execute_dwg_export_request(workflow: Any, request: DWGExportRequest) -> Any:
    """Translate the presentation request into the plugin workflow contract."""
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
        return execute_dwg_export_request(workflow, request)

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
