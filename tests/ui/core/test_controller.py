# ============================================================
# File: tests/ui/core/test_controller.py
# GridForge V2 — Controller Tests
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from core.application import Application
from ui.core.controller import Controller


def application_double() -> tuple[Application, dict[str, int], list[object]]:
    application = object.__new__(Application)
    counters = {"undo": 0, "redo": 0, "undo_project": 0, "redo_project": 0}
    executed: list[object] = []

    application.execute = lambda command: executed.append(command) or "executed"
    application.undo = lambda: counters.__setitem__("undo", counters["undo"] + 1) or "undo"
    application.redo = lambda: counters.__setitem__("redo", counters["redo"] + 1) or "redo"
    application.undo_project = lambda: counters.__setitem__("undo_project", counters["undo_project"] + 1) or "undo_project"
    application.redo_project = lambda: counters.__setitem__("redo_project", counters["redo_project"] + 1) or "redo_project"
    application.can_undo_project = lambda: True
    application.can_redo_project = lambda: False
    application.can_undo = lambda: True
    application.can_redo = lambda: False
    application.undo_count = lambda: 1
    application.redo_count = lambda: 0
    return application, counters, executed


def test_initial_state_has_application_but_no_core():
    application, _, _ = application_double()
    controller = Controller(application=application)

    try:
        assert controller.get_application() is application
        assert not hasattr(controller, "core")
        assert not hasattr(controller, "get_core")
        assert not hasattr(controller, "set_core")
        assert not hasattr(controller, "_core")
    finally:
        controller.dispose()


def test_tool_selection_is_delegated_to_authoritative_tool_manager():
    class ToolManagerDouble:
        active_tool_id = None
        activation_kwargs = None
        def activate(self, tool_id, **kwargs):
            self.active_tool_id = tool_id
            self.activation_kwargs = kwargs
        def deactivate(self):
            self.active_tool_id = None

    controller = Controller()
    manager = ToolManagerDouble()
    controller.bind_tool_manager(manager)
    try:
        controller.set_tool("bus")
        assert controller.get_tool_id() == "bus"
        assert manager.activation_kwargs == {"cancel_active_creation": True}
        controller.set_tool("line")
        assert controller.get_tool_id() == "line"
        controller.clear_tool()
        assert controller.get_tool_id() is None
    finally:
        controller.dispose()

def test_project_context_is_ui_coordination_state():
    controller = Controller()
    project = object()

    try:
        controller.set_project(project)
        assert controller.get_project() is project
        controller.reset_state()
        assert controller.get_project() is None
    finally:
        controller.dispose()


def test_mutation_and_history_delegate_to_application():
    application, counters, executed = application_double()
    controller = Controller(application=application)

    try:
        assert controller.execute_command("command") == "executed"
        assert controller.undo() == "undo"
        assert controller.redo() == "redo"
        assert controller.undo_project() == "undo_project"
        assert controller.redo_project() == "redo_project"
        assert executed == ["command"]
        assert counters == {"undo": 1, "redo": 1, "undo_project": 1, "redo_project": 1}
        assert controller.can_undo() is True
        assert controller.can_redo() is False
        assert controller.undo_count() == 1
        assert controller.redo_count() == 0
        assert controller.get_command_state() == {
            "can_undo": True,
            "can_redo": False,
            "undo_count": 1,
            "redo_count": 0,
            "can_undo_project": True,
            "can_redo_project": False,
        }
    finally:
        controller.dispose()


def test_mutation_requires_application():
    controller = Controller()

    try:
        for operation in (
            lambda: controller.execute_command("command"),
            controller.undo,
            controller.redo,
        ):
            try:
                operation()
            except RuntimeError:
                continue
            raise AssertionError("operation must require Application")
    finally:
        controller.dispose()


def test_dispose_removes_application_reference():
    application, _, _ = application_double()
    controller = Controller(application=application)
    controller.dispose()
    assert controller.get_application() is None
