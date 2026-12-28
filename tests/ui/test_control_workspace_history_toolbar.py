from __future__ import annotations

from types import SimpleNamespace

from core.application.bootstrap import create_application
from core.network.network import Network
from ui.control.control_workspace import ControlWorkspace
from ui.core.qt import QPushButton
from ui.core.selection_manager import SelectionManager


def test_control_workspace_history_toolbar_dispatches_project_scoped_application_actions(
    qapp, monkeypatch
):
    application = create_application(Network())
    workspace = ControlWorkspace(
        application=application,
        selection_manager=SelectionManager(),
    )
    state = {"undo": True, "redo": False}
    calls = []

    def undo_project():
        calls.append("undo_project")
        state.update(undo=False, redo=True)
        return SimpleNamespace(success=True, message="Undid project command.")

    def redo_project():
        calls.append("redo_project")
        state.update(undo=True, redo=False)
        return SimpleNamespace(success=True, message="Redid project command.")

    monkeypatch.setattr(application, "can_undo_project", lambda: state["undo"])
    monkeypatch.setattr(application, "can_redo_project", lambda: state["redo"])
    monkeypatch.setattr(application, "undo_project", undo_project)
    monkeypatch.setattr(application, "redo_project", redo_project)
    monkeypatch.setattr(application, "stop_control_scheduler", lambda: None)
    monkeypatch.setattr(workspace._coordinator, "refresh_current", lambda: None)

    workspace._refresh_history_actions()
    buttons = {
        button.text(): button
        for button in workspace.findChildren(QPushButton)
    }

    assert buttons["Undo Project"].isEnabled() is True
    assert buttons["Redo Project"].isEnabled() is False

    buttons["Undo Project"].click()
    assert calls == ["undo_project"]
    assert buttons["Undo Project"].isEnabled() is False
    assert buttons["Redo Project"].isEnabled() is True

    buttons["Redo Project"].click()
    assert calls == ["undo_project", "redo_project"]
    assert buttons["Undo Project"].isEnabled() is True
    assert buttons["Redo Project"].isEnabled() is False

    workspace.dispose()
