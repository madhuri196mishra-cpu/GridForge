from __future__ import annotations

from types import SimpleNamespace

from core.application.bootstrap import create_application
from core.application.commands.control_commands import AddControlComponent, AddLadderRung
from core.application.events import ApplicationEvent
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



def test_control_toolbar_actions_dispatch_application_commands(qapp, monkeypatch):
    application = create_application(Network())
    workspace = ControlWorkspace(
        application=application,
        selection_manager=SelectionManager(),
    )
    model = SimpleNamespace(
        rungs=(
            SimpleNamespace(rung_id="rung-1", order=0, enabled=True),
            SimpleNamespace(rung_id="rung-2", order=1, enabled=True),
        )
    )
    dispatched = []
    monkeypatch.setattr(application, "read_control", lambda: model)
    monkeypatch.setattr(
        application,
        "execute",
        lambda command: dispatched.append(command) or SimpleNamespace(success=True),
    )
    workspace._toolbar.set_editing_enabled(True)
    buttons = {
        button.text(): button
        for button in workspace.findChildren(QPushButton)
    }

    buttons["Add Rung"].click()
    assert dispatched[-1].command_type == "control.add_rung"
    assert dispatched[-1].payload["order"] == 2

    workspace._interaction._selected_rung_id = "rung-2"
    buttons["Remove Rung"].click()
    assert dispatched[-1].command_type == "control.remove_rung"
    assert dispatched[-1].payload["rung_id"] == "rung-2"

    workspace._interaction._selected_component_id = "component-2"
    buttons["Remove Component"].click()
    assert dispatched[-1].command_type == "control.remove_component"
    assert dispatched[-1].payload["component_id"] == "component-2"

    buttons["Enable / Disable"].click()
    assert dispatched[-1].payload["rung_id"] == "rung-2"
    assert dispatched[-1].payload["enabled"] is False

    buttons["Move Up"].click()
    assert dispatched[-1].payload["rung_id"] == "rung-2"
    assert dispatched[-1].payload["order"] == 0

    workspace.dispose()



def test_control_workspace_refreshes_canvas_and_status_from_application_events(qapp):
    application = create_application(Network())
    workspace = ControlWorkspace(
        application=application,
        selection_manager=SelectionManager(),
    )
    application.event_bus.subscribe(
        ApplicationEvent,
        workspace.update_coordinator.refresh,
    )

    rung_result = application.execute(AddLadderRung(rung_id="rung-refresh", order=0))
    assert rung_result.success is True
    component_result = application.execute(
        AddControlComponent(
            component_id="contact-refresh",
            component_type="normally_open_contact",
            rung_id="rung-refresh",
        )
    )
    assert component_result.success is True

    read_model = workspace.canvas.control_read_model
    assert read_model is not None
    assert any(rung.rung_id == "rung-refresh" for rung in read_model.rungs)
    assert any(component.component_id == "contact-refresh" for component in read_model.components)
    status_label = workspace.editor_status.findChild(QLabel)
    assert status_label is not None
    assert "1 rung(s)" in status_label.text()
    assert "1 component(s)" in status_label.text()

    workspace.dispose()
