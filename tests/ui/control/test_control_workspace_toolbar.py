from __future__ import annotations

from core.application.bootstrap import create_application
from core.network.network import Network
from ui.control.control_toolbar import ControlToolbar
from ui.control.control_workspace import ControlWorkspace
from ui.core.qt import QLabel, QPushButton
from ui.core.selection_manager import SelectionManager


def test_control_workspace_exposes_toolbar_as_part_of_editor_surface(qapp):
    application = create_application(Network())
    workspace = ControlWorkspace(
        application=application,
        selection_manager=SelectionManager(),
    )

    assert workspace.editor_canvas is workspace
    assert workspace.findChild(ControlToolbar, "ControlToolbar") is not None
    assert workspace.layout().count() == 2

    workspace.dispose()


def test_control_cycle_action_fails_closed_without_active_project(qapp):
    application = create_application(Network())
    workspace = ControlWorkspace(
        application=application,
        selection_manager=SelectionManager(),
    )

    workspace._execute_cycle()

    status_label = workspace.editor_status.findChild(QLabel)
    assert status_label is not None
    assert status_label.text().startswith("Control cycle blocked:")
    assert all(not button.isEnabled() for button in workspace.findChildren(QPushButton))

    workspace.dispose()
