# ============================================================
# File: tests/ui/core/test_tool_manager.py
# GridForge V2 — ToolManager Tests
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

import pytest
from types import SimpleNamespace

from ui.core.tool_manager import ToolManager


class Tool:
    def __init__(self, **dependencies):
        self.dependencies = dependencies
        self.active = False
        self.disposed = False

    def activate(self):
        self.active = True

    def deactivate(self):
        self.active = False

    def cancel(self):
        return True

    def reset(self):
        pass

    def dispose(self):
        self.disposed = True


@pytest.fixture
def dependencies():
    return {
        "controller": object(),
        "application": object(),
        "selection_manager": object(),
        "snap_system": object(),
    }


def test_requires_canonical_application_dependencies(dependencies):
    manager = ToolManager(**dependencies)
    assert manager.application is dependencies["application"]
    assert manager.selection_manager is dependencies["selection_manager"]
    assert manager.snap_system is dependencies["snap_system"]


def test_rejects_missing_application(dependencies):
    dependencies.pop("application")
    with pytest.raises(TypeError):
        ToolManager(**dependencies)


def test_rejects_obsolete_command_manager_keyword(dependencies):
    dependencies["command_manager"] = object()
    with pytest.raises(TypeError):
        ToolManager(**dependencies)


def test_registered_tool_receives_one_canonical_dependency_contract(dependencies):
    manager = ToolManager(**dependencies)
    created = []

    def factory(**kwargs):
        created.append(kwargs)
        return Tool(**kwargs)

    manager.register_tool("test", factory)
    manager.activate("test")

    assert len(created) == 1
    assert created[0]["controller"] is dependencies["controller"]
    assert created[0]["application"] is dependencies["application"]
    assert created[0]["selection_manager"] is dependencies["selection_manager"]
    assert created[0]["snap_system"] is dependencies["snap_system"]
    assert manager.get_current_tool().active is True


class ActiveCreationContext:
    active = True

    def snapshot_draft(self):
        return None

    def restore_draft(self, draft):
        return None

    def cancel(self):
        self.active = False


def test_lifecycle_aware_switch_cancels_only_transient_creation(dependencies):
    context = ActiveCreationContext()
    manager = ToolManager(**dependencies, creation_context=context)
    first = Tool()
    second = Tool()
    manager.register_tool("first", lambda **_: first)
    manager.register_tool("second", lambda **_: second)
    manager.activate("first")

    manager.activate("second", cancel_active_creation=True)

    assert context.active is False
    assert first.active is False
    assert second.active is True
    assert manager.get_current_tool_id() == "second"


def test_strict_switch_still_rejects_active_creation(dependencies):
    context = ActiveCreationContext()
    manager = ToolManager(**dependencies, creation_context=context)
    first = Tool()
    second = Tool()
    manager.register_tool("first", lambda **_: first)
    manager.register_tool("second", lambda **_: second)
    manager.activate("first")

    with pytest.raises(RuntimeError, match="explicitly cancelled"):
        manager.activate("second")

    assert context.active is True
    assert first.active is True
    assert manager.get_current_tool_id() == "first"


def test_failed_activation_restores_previous_tool(dependencies):
    manager = ToolManager(**dependencies)
    first = Tool()

    class FailingTool(Tool):
        def activate(self):
            raise RuntimeError("activation failure")

    manager.register_tool("first", lambda **_: first)
    manager.register_tool("second", lambda **_: FailingTool())
    manager.activate("first")

    with pytest.raises(RuntimeError, match="activation failure"):
        manager.activate("second")

    assert manager.get_current_tool() is first
    assert manager.get_current_tool_id() == "first"
    assert first.active is True


def test_manager_owns_tool_lifecycle(dependencies):
    manager = ToolManager(**dependencies)
    tool = Tool()
    manager.register_tool("test", lambda **_: tool)
    manager.activate("test")
    manager.dispose()

    assert tool.disposed is True


class SnapshotCreationContext:
    def __init__(self):
        self.active = True
        self.draft = {"values": {"rating_kv": 33}, "placement": (120.0, 240.0)}

    def snapshot_draft(self):
        return dict(self.draft) if self.active else None

    def restore_draft(self, draft):
        self.draft = dict(draft) if draft is not None else None
        self.active = draft is not None

    def cancel(self):
        self.active = False
        self.draft = None


class SnapshotTool(Tool):
    def __init__(self):
        super().__init__()
        self.restored_state = None

    def snapshot_transient_creation_state(self):
        return {"active_draft_id": "bus-draft-001"}

    def restore_transient_creation_state(self, state):
        self.restored_state = state


def test_document_switch_suspends_and_restores_creation_draft_per_document(dependencies):
    application = SimpleNamespace(
        presentation=SimpleNamespace(document_id="document-a")
    )
    dependencies["application"] = application
    context = SnapshotCreationContext()
    manager = ToolManager(**dependencies, creation_context=context)
    placement_tool = SnapshotTool()
    select_tool = Tool()
    manager.register_tool("bus", lambda **_: placement_tool)
    manager.register_tool("select", lambda **_: select_tool)
    manager.activate("bus")

    manager.suspend_active_creation_for_document_switch()

    assert manager.get_current_tool_id() == "select"
    assert context.active is False
    assert placement_tool.active is False

    application.presentation = SimpleNamespace(document_id="document-b")
    assert manager.restore_suspended_creation_for_document("document-b") is False

    application.presentation = SimpleNamespace(document_id="document-a")
    assert manager.restore_suspended_creation_for_document("document-a") is True
    assert manager.get_current_tool_id() == "bus"
    assert context.active is True
    assert context.draft == {"values": {"rating_kv": 33}, "placement": (120.0, 240.0)}
    assert placement_tool.restored_state == {"active_draft_id": "bus-draft-001"}


def test_suspended_creation_is_removed_when_document_is_closed(dependencies):
    application = SimpleNamespace(
        presentation=SimpleNamespace(document_id="document-a")
    )
    dependencies["application"] = application
    context = SnapshotCreationContext()
    manager = ToolManager(**dependencies, creation_context=context)
    placement_tool = SnapshotTool()
    manager.register_tool("bus", lambda **_: placement_tool)
    manager.register_tool("select", lambda **_: Tool())
    manager.activate("bus")

    manager.suspend_active_creation_for_document_switch()
    manager.prune_suspended_creation_documents({"document-b"})

    assert manager.restore_suspended_creation_for_document("document-a") is False


def test_project_transition_discards_all_suspended_creation(dependencies):
    application = SimpleNamespace(
        presentation=SimpleNamespace(document_id="document-a")
    )
    dependencies["application"] = application
    context = SnapshotCreationContext()
    manager = ToolManager(**dependencies, creation_context=context)
    manager.register_tool("bus", lambda **_: SnapshotTool())
    manager.register_tool("select", lambda **_: Tool())
    manager.activate("bus")

    manager.suspend_active_creation_for_document_switch()
    manager.clear_suspended_creation_states()

    assert manager.restore_suspended_creation_for_document("document-a") is False
