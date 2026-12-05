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
            "Export the active electrical project as separate SLD, Control, "
            "or Protection CAD drawings."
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
) -> Callable[[], Any]:
    """Create the menu callback around a composition-injected export workflow."""
    if not callable(on_export):
        raise TypeError("on_export must be callable")

    def open_dialog() -> Any:
        dialog = DWGExportDialog(on_export, parent=parent)
        return dialog.exec()

    return open_dialog


__all__ = [
    "DWG_EXPORT_ACTION_ID",
    "create_dwg_export_dialog_handler",
    "register_dwg_export_action",
]
