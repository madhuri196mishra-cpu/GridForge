from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from core.application.application import Application
from core.application.command import Command
from core.application.command_manager import CommandManager
from core.application.draft.collection import DraftNetworkCollection
from core.application.draft.network import DraftNetwork
from core.application.results import ApplicationResult
from core.application.history import CommandHistory


def _record(
    history: CommandHistory,
    name: str,
    *,
    scope_key: str,
    scope_kind: str = "document",
    project_id: str = "project-1",
    activation_generation: int = 1,
    document_id: str | None = None,
):
    command = Command(
        command_type=f"test.{name}",
        payload={"document_id": document_id} if document_id else {},
        command_id=uuid4(),
    )
    return history.record(
        command,
        description=name,
        undo_operations=(lambda: None,),
        scope_key=scope_key,
        scope_kind=scope_kind,
        project_id=project_id,
        activation_generation=activation_generation,
        document_id=document_id,
    )


def _move_latest_to_redo(history: CommandHistory, scope_key: str):
    record = history.pop_undo(scope_key=scope_key)
    assert record is not None
    history.move_undo_to_redo(record)
    return record


def test_interleaved_document_histories_are_independently_ordered():
    history = CommandHistory()
    a1 = _record(history, "a1", scope_key="document:p:1:A", document_id="A")
    b1 = _record(history, "b1", scope_key="document:p:1:B", document_id="B")
    a2 = _record(history, "a2", scope_key="document:p:1:A", document_id="A")

    assert history.peek_undo("document:p:1:A") is a2
    assert history.peek_undo("document:p:1:B") is b1

    assert history.pop_undo("document:p:1:A") is a2
    assert history.peek_undo("document:p:1:A") is a1
    assert history.peek_undo("document:p:1:B") is b1


def test_switching_documents_preserves_each_documents_redo():
    history = CommandHistory()
    a1 = _record(history, "a1", scope_key="document:p:1:A", document_id="A")
    b1 = _record(history, "b1", scope_key="document:p:1:B", document_id="B")

    _move_latest_to_redo(history, "document:p:1:A")
    _move_latest_to_redo(history, "document:p:1:B")

    assert history.peek_redo("document:p:1:A") is a1
    assert history.peek_redo("document:p:1:B") is b1


def test_new_document_edit_invalidates_only_that_documents_redo():
    history = CommandHistory()
    a1 = _record(history, "a1", scope_key="document:p:1:A", document_id="A")
    b1 = _record(history, "b1", scope_key="document:p:1:B", document_id="B")
    _move_latest_to_redo(history, "document:p:1:A")
    _move_latest_to_redo(history, "document:p:1:B")

    a2 = _record(history, "a2", scope_key="document:p:1:A", document_id="A")

    assert history.peek_redo("document:p:1:A") is None
    assert history.peek_redo("document:p:1:B") is b1
    assert history.peek_undo("document:p:1:A") is a2
    assert a1 not in history.redo_commands()


def test_project_mutation_invalidates_redo_for_same_activation_only():
    history = CommandHistory()
    a = _record(history, "a", scope_key="document:p:4:A", document_id="A",
                project_id="p", activation_generation=4)
    b = _record(history, "b", scope_key="document:p:4:B", document_id="B",
                project_id="p", activation_generation=4)
    other = _record(history, "other", scope_key="document:q:4:C", document_id="C",
                    project_id="q", activation_generation=4)
    _move_latest_to_redo(history, "document:p:4:A")
    _move_latest_to_redo(history, "document:p:4:B")
    _move_latest_to_redo(history, "document:q:4:C")

    _record(history, "core", scope_key="project:p:4", scope_kind="project",
            project_id="p", activation_generation=4)

    assert history.peek_redo("document:p:4:A") is None
    assert history.peek_redo("document:p:4:B") is None
    assert history.peek_redo("document:q:4:C") is other


def test_closing_document_purges_undo_redo_records_and_inverse_references():
    history = CommandHistory()
    a = _record(history, "a", scope_key="document:p:1:A", document_id="A")
    b = _record(history, "b", scope_key="document:p:1:B", document_id="B")
    _move_latest_to_redo(history, "document:p:1:A")

    history.purge_scope("document:p:1:A")

    assert history.undo_commands("document:p:1:A") == ()
    assert history.redo_commands("document:p:1:A") == ()
    assert history.peek_undo("document:p:1:B") is b
    assert a not in history.undo_commands()
    assert a not in history.redo_commands()


def test_project_replacement_uses_a_distinct_activation_scope():
    history = CommandHistory()
    old = _record(history, "old", scope_key="document:p:1:A", document_id="A",
                  project_id="p", activation_generation=1)
    new = _record(history, "new", scope_key="document:p:2:A", document_id="A",
                  project_id="p", activation_generation=2)

    assert history.peek_undo("document:p:1:A") is old
    assert history.peek_undo("document:p:2:A") is new



def test_draft_network_commands_are_document_scoped():
    application = object.__new__(Application)
    application._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        presentation=SimpleNamespace(document_id="document-A"),
    )
    command = Command(
        command_type="draft.add_equipment",
        payload={"document_id": "document-A"},
        command_id=uuid4(),
    )

    assert application._command_history_scope(command) == {
        "scope_kind": "document",
        "project_id": "project-1",
        "activation_generation": 3,
        "document_id": "document-A",
    }


def test_core_commands_keep_project_scope_while_an_sld_is_active():
    application = object.__new__(Application)
    application._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        presentation=SimpleNamespace(document_id="document-A"),
    )
    command = Command(
        command_type="model.create_bus",
        payload={"bus_id": "BUS-001"},
        command_id=uuid4(),
    )

    assert application._command_history_scope(command) == {
        "scope_kind": "project",
        "project_id": "project-1",
        "activation_generation": 3,
        "document_id": None,
    }



def test_invalid_document_scope_is_rejected_before_handler_mutation():
    calls = []

    def handler(command, context, transaction):
        calls.append(command.command_type)
        return ApplicationResult.success_result(message="mutated")

    manager = CommandManager(
        context=object(),
        handlers={"draft.add_equipment": handler},
    )

    def reject_scope(command):
        raise RuntimeError("No active SLD document is available.")

    manager.set_history_scope_provider(reject_scope)
    command = Command(
        command_type="draft.add_equipment",
        payload={"document_id": "closed-document"},
        command_id=uuid4(),
    )

    with pytest.raises(RuntimeError, match="No active SLD document"):
        manager.execute(command)

    assert calls == []
    assert manager.undo_count() == 0



def test_draft_to_core_commit_keeps_project_history_scope():
    application = object.__new__(Application)
    application._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        presentation=SimpleNamespace(document_id="document-A"),
    )
    command = Command(
        command_type="network.commit_draft",
        payload={"document_id": "document-A"},
        command_id=uuid4(),
    )

    assert application._command_history_scope(command) == {
        "scope_kind": "project",
        "project_id": "project-1",
        "activation_generation": 3,
        "document_id": "document-A",
    }



def test_sld_selection_batch_with_core_mutation_uses_project_history():
    application = object.__new__(Application)
    application._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        presentation=SimpleNamespace(document_id="document-A"),
    )
    child = Command(
        command_type="model.delete_bus",
        payload={"bus_id": "BUS-001"},
        command_id=uuid4(),
    )
    command = Command(
        command_type="sld.delete_selection_batch",
        payload={"commands": (child,), "document_id": "document-A"},
        command_id=uuid4(),
    )

    assert application._command_history_scope(command) == {
        "scope_kind": "project",
        "project_id": "project-1",
        "activation_generation": 3,
        "document_id": "document-A",
    }


def test_presentation_only_selection_batch_remains_document_scoped():
    application = object.__new__(Application)
    application._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        presentation=SimpleNamespace(document_id="document-A"),
    )
    command = Command(
        command_type="sld.delete_selection_batch",
        payload={"commands": (), "document_id": "document-A"},
        command_id=uuid4(),
    )

    assert application._command_history_scope(command) == {
        "scope_kind": "document",
        "project_id": "project-1",
        "activation_generation": 3,
        "document_id": "document-A",
    }



def test_draft_history_events_identify_the_owning_sld_document():
    published = []
    application = object.__new__(Application)
    application._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        presentation=SimpleNamespace(document_id="document-A"),
    )
    application._event_bus = SimpleNamespace(publish=published.append)
    command = Command(
        command_type="draft.add_equipment",
        payload={"document_id": "document-A"},
        command_id=uuid4(),
    )

    application._publish_semantic_events(
        command,
        ApplicationResult.success_result(message="undo"),
        operation="undo",
    )

    assert len(published) == 1
    assert published[0].payload["document_id"] == "document-A"
    assert published[0].payload["operation"] == "undo"



def test_application_can_read_inactive_document_draft_without_switching_tabs():
    from threading import RLock

    application = object.__new__(Application)
    application._execution_lock = RLock()
    application._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        presentation=SimpleNamespace(document_id="document-B"),
    )
    collection = DraftNetworkCollection("project-1", 3)
    collection.set("document-A", DraftNetwork.empty("project-1", 3))
    collection.set("document-B", DraftNetwork.empty("project-1", 3))
    application._draft_network_collection = collection
    application._draft_network = None

    snapshot = application.read_draft_network(document_id="document-A")

    assert snapshot is not None
    assert application.presentation.document_id == "document-B"


def test_draft_projection_caches_inactive_document_without_replacing_active_snapshot():
    from ui.canvas.draft_sld_projection import DraftSLDProjection

    class FakeApplication:
        presentation = SimpleNamespace(document_id="document-B")

        def read_draft_network(self, document_id=None):
            target = document_id or self.presentation.document_id
            return {
                "equipment": [{
                    "draft_id": f"{target}-equipment",
                    "equipment_type": "bus",
                    "placement": (1.0, 2.0),
                    "presentation": {},
                    "terminal_contract": (),
                }],
                "connections": [],
            }

    projection = DraftSLDProjection(application=FakeApplication())
    active = projection.activate_document("document-B")
    inactive = projection.project(document_id="document-A")

    assert active.nodes[0].draft_id == "document-B-equipment"
    assert inactive.nodes[0].draft_id == "document-A-equipment"
    assert projection.snapshot.nodes[0].draft_id == "document-B-equipment"

    projection.activate_document("document-A")
    assert projection.snapshot.nodes[0].draft_id == "document-A-equipment"


def test_inactive_draft_changed_event_updates_cache_without_changing_active_projection():
    from core.application.events import DraftChanged
    from ui.canvas.draft_sld_projection import DraftSLDProjection

    class FakeApplication:
        presentation = SimpleNamespace(document_id="document-B")

        def read_draft_network(self, document_id=None):
            target = document_id or self.presentation.document_id
            return {
                "equipment": [{
                    "draft_id": f"{target}-updated",
                    "equipment_type": "bus",
                    "placement": (1.0, 2.0),
                    "presentation": {},
                    "terminal_contract": (),
                }],
                "connections": [],
            }

    projection = DraftSLDProjection(application=FakeApplication())
    projection.activate_document("document-B")
    event = DraftChanged(
        operation="undo",
        metadata={"document_id": "document-A"},
    )

    projection.refresh(event)

    assert projection.snapshot.nodes[0].draft_id == "document-B-updated"
    assert projection.snapshot_for_document("document-A").nodes[0].draft_id == "document-A-updated"



def test_coordinator_does_not_refresh_visible_canvas_for_inactive_draft_event():
    from core.application.events import DraftChanged
    from ui.events.sld_update_coordinator import SLDUpdateCoordinator
    from ui.sld.sld_document import SLDDocument

    visible_refreshes = []
    projection_events = []
    active_document = SLDDocument("document-B", project_id="project-1")
    coordinator = object.__new__(SLDUpdateCoordinator)
    coordinator._disposed = False
    coordinator._application = SimpleNamespace(presentation=active_document)
    coordinator._document = active_document
    coordinator._draft_projection = SimpleNamespace(
        refresh=projection_events.append,
    )
    coordinator._canvas_refresh = lambda: visible_refreshes.append("refresh")
    coordinator._last_reconciliation_error = None

    event = DraftChanged(
        operation="redo",
        metadata={"document_id": "document-A"},
    )
    coordinator._refresh_event(event)

    assert projection_events == [event]
    assert visible_refreshes == []



def test_project_history_availability_requires_originating_document_to_be_active():
    record = SimpleNamespace(document_id="document-A")
    manager = SimpleNamespace(
        undo_commands=lambda scope_key=None: (record,),
        redo_commands=lambda scope_key=None: (),
        can_undo=lambda scope_key=None: True,
        can_redo=lambda scope_key=None: False,
    )
    application = object.__new__(Application)
    application._command_manager = manager
    lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        presentation=SimpleNamespace(document_id="document-B"),
    )
    application._project_lifecycle = lifecycle

    assert application.can_undo_project() is False

    lifecycle.presentation = SimpleNamespace(document_id="document-A")
    assert application.can_undo_project() is True


def test_command_manager_preserves_document_owner_for_project_scoped_commands():
    manager = CommandManager(context=object(), handlers={})
    manager.set_history_scope_provider(
        lambda command: {
            "scope_kind": "project",
            "project_id": "project-1",
            "activation_generation": 3,
            "document_id": "document-A",
        }
    )

    scope = manager._history_scope(Command(
        command_type="network.commit_draft",
        payload={"document_id": "document-A"},
        command_id=uuid4(),
    ))

    assert scope["scope_kind"] == "project"
    assert scope["scope_key"] == "project:project-1:3"
    assert scope["document_id"] == "document-A"



def test_document_edit_invalidates_redo_for_project_record_owned_by_that_document():
    history = CommandHistory()
    commit = _record(
        history,
        "commit-A",
        scope_key="project:p:1",
        scope_kind="project",
        project_id="p",
        activation_generation=1,
        document_id="A",
    )
    _move_latest_to_redo(history, "project:p:1")

    _record(
        history,
        "edit-B",
        scope_key="document:p:1:B",
        project_id="p",
        activation_generation=1,
        document_id="B",
    )
    assert history.peek_redo("project:p:1") is commit

    _record(
        history,
        "edit-A",
        scope_key="document:p:1:A",
        project_id="p",
        activation_generation=1,
        document_id="A",
    )
    assert history.peek_redo("project:p:1") is None



def test_closing_document_purges_its_mixed_project_history_records():
    history = CommandHistory()
    document_record = _record(
        history,
        "document-edit",
        scope_key="document:p:1:A",
        project_id="p",
        activation_generation=1,
        document_id="A",
    )
    project_record = _record(
        history,
        "project-commit",
        scope_key="project:p:1",
        scope_kind="project",
        project_id="p",
        activation_generation=1,
        document_id="A",
    )
    other_document_record = _record(
        history,
        "other-document-edit",
        scope_key="document:p:1:B",
        project_id="p",
        activation_generation=1,
        document_id="B",
    )
    _move_latest_to_redo(history, "document:p:1:A")
    _move_latest_to_redo(history, "project:p:1")
    history.purge_document("p", 1, "A")

    assert document_record not in history.undo_commands()
    assert document_record not in history.redo_commands()
    assert project_record not in history.undo_commands()
    assert project_record not in history.redo_commands()
    assert history.peek_undo("document:p:1:B") is other_document_record
