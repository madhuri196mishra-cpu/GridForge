from __future__ import annotations

from core.application.application import Application
from core.application.command_manager import CommandManager
from core.application.results import ApplicationResult
from types import SimpleNamespace


class FakeCommandManager(CommandManager):
    def __init__(self) -> None:
        pass

    def undo(self, scope_key=None):
        return ApplicationResult.success_result(message="undo")

    def redo(self, scope_key=None):
        return ApplicationResult.success_result(message="redo")

    def can_undo(self, scope_key=None):
        return True

    def can_redo(self, scope_key=None):
        return False

    def undo_count(self, scope_key=None):
        return 2

    def redo_count(self, scope_key=None):
        return 3

    def undo_commands(self, scope_key=None):
        if scope_key is not None and scope_key.startswith("project:"):
            return (SimpleNamespace(document_id=None),)
        return ()

    def redo_commands(self, scope_key=None):
        return ()

    def clear_history(self):
        return "cleared"


def test_application_exposes_command_history_through_canonical_facade():
    command_manager = FakeCommandManager()
    application = Application(command_manager=command_manager)

    assert application.can_undo() is False
    assert application.can_redo() is False
    assert application.undo_count() == 0
    assert application.redo_count() == 0
    assert application.undo_commands() == ()
    assert application.redo_commands() == ()

    # Project history is a deliberate, separate scope when no SLD document
    # is active; it must not leak into the ordinary document Undo/Redo state.
    assert application.can_undo_project() is True
    assert application.can_redo_project() is False
    application.clear_history()



def test_document_history_fails_closed_when_no_sld_document_is_active():
    application = Application(command_manager=FakeCommandManager())

    assert application.can_undo() is False
    assert application.can_redo() is False
    assert application.undo_count() == 0
    assert application.redo_count() == 0
    assert application.undo_commands() == ()
    assert application.redo_commands() == ()
    assert application.undo() is None
    assert application.redo() is None
