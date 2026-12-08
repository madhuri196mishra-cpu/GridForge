from __future__ import annotations

from types import SimpleNamespace

from core.application.commands.draft_commands import ReconnectDraftConnectionCommand
from core.application.draft.handlers import DraftCommandHandlers
from core.application.draft.network import DraftConnection, DraftEndpointReference, DraftNetwork
from core.application.transaction import Transaction


def test_reconnect_command_is_exported_from_public_command_package():
    from core.application.commands import (
        RECONNECT_DRAFT_CONNECTION,
        ReconnectDraftConnectionCommand as PublicReconnectDraftConnectionCommand,
    )

    assert RECONNECT_DRAFT_CONNECTION == "draft.reconnect_connection"
    assert PublicReconnectDraftConnectionCommand is ReconnectDraftConnectionCommand


def _junction(name: str) -> DraftEndpointReference:
    return DraftEndpointReference("junction", name, scope="core")


def _core_network():
    return SimpleNamespace(get_junction=lambda junction_id: object())



def test_draft_reconnect_preserves_identity_route_layer_and_rolls_back():
    draft = DraftNetwork("project-1", 1)
    source, target, replacement = map(_junction, ("J1", "J2", "J3"))
    original = DraftConnection(
        connection_id="draft-wire-1",
        source=source,
        target=target,
        route={"routing_mode": "orthogonal", "ownership": "engineer", "points": ((10.0, 20.0),)},
        validation_state={"errors": ("stale validation",), "valid": False},
        layer_id="protection",
    )
    draft.add_connection(original)
    command = ReconnectDraftConnectionCommand(
        connection_id=original.connection_id,
        expected_source=source.to_dict(),
        expected_target=target.to_dict(),
        end="target",
        replacement_endpoint=replacement.to_dict(),
        project_id="project-1",
        activation_generation=1,
        document_id="document-1",
    )
    transaction = Transaction()
    handler = DraftCommandHandlers(lambda document_id: draft).handlers()["draft.reconnect_connection"]
    result = handler(command, SimpleNamespace(network=_core_network()), transaction)

    assert result.success
    updated = draft.connections[0]
    assert updated.connection_id == "draft-wire-1"
    assert updated.source == source
    assert updated.target == replacement
    assert dict(updated.route) == dict(original.route)
    assert updated.layer_id == "protection"
    assert dict(updated.validation_state) == {}

    transaction.rollback()
    restored = draft.connections[0]
    assert restored.source == source
    assert restored.target == target
    assert dict(restored.route) == dict(original.route)
    assert restored.layer_id == "protection"


def test_draft_reconnect_rejects_stale_endpoint_snapshot_without_mutation():
    draft = DraftNetwork("project-1", 1)
    source, target, replacement = map(_junction, ("J1", "J2", "J3"))
    draft.add_connection(DraftConnection("draft-wire-2", source, target))
    command = ReconnectDraftConnectionCommand(
        connection_id="draft-wire-2",
        expected_source=source.to_dict(),
        expected_target=replacement.to_dict(),
        end="target",
        replacement_endpoint=_junction("J4").to_dict(),
        project_id="project-1",
        activation_generation=1,
        document_id="document-1",
    )
    transaction = Transaction()
    handler = DraftCommandHandlers(lambda document_id: draft).handlers()["draft.reconnect_connection"]

    try:
        handler(command, SimpleNamespace(network=None), transaction)
    except ValueError as exc:
        assert "endpoints changed" in str(exc)
    else:
        raise AssertionError("stale reconnect selection should be rejected")

    assert draft.connections[0].target == target


def test_draft_simple_wire_rejects_two_terminals_owned_by_same_equipment():
    draft = DraftNetwork("project-1", 1)
    first = DraftEndpointReference.terminal(
        draft_id="breaker-1", equipment_type="breaker", terminal_role="from", scope="core"
    )
    second = DraftEndpointReference.terminal(
        draft_id="breaker-1", equipment_type="breaker", terminal_role="to", scope="core"
    )
    try:
        draft.add_connection(DraftConnection("draft-wire-self", first, second))
    except ValueError as exc:
        assert "same equipment" in str(exc)
    else:
        raise AssertionError("same-equipment Simple Wire endpoints should be rejected")



def test_draft_restore_rejects_unexpected_replacement_identity():
    draft = DraftNetwork("project-1", 1)
    source, target, replacement = map(_junction, ("J10", "J11", "J12"))
    original = DraftConnection("draft-wire-guard", source, target)
    draft.add_connection(original)
    snapshot = draft.snapshot_state()
    expected = DraftConnection("draft-wire-guard", source, replacement)
    draft.replace_connection(expected)
    unexpected = DraftConnection("draft-wire-guard", source, _junction("J13"))
    draft.replace_connection(unexpected)

    try:
        draft.restore_state(
            snapshot,
            expected_replacements={"draft-wire-guard": expected},
        )
    except ValueError as exc:
        assert "unexpected object" in str(exc)
    else:
        raise AssertionError("rollback must reject an unrelated replacement object")

 
def test_draft_reconnect_rejects_stale_project_generation_without_mutation():
    draft = DraftNetwork("project-1", 2)
    source, target, replacement = map(_junction, ("J20", "J21", "J22"))
    original = DraftConnection("draft-wire-generation", source, target)
    draft.add_connection(original)
    command = ReconnectDraftConnectionCommand(
        connection_id=original.connection_id,
        expected_source=source.to_dict(),
        expected_target=target.to_dict(),
        end="target",
        replacement_endpoint=replacement.to_dict(),
        project_id="project-1",
        activation_generation=1,
        document_id="document-1",
    )
    handler = DraftCommandHandlers(lambda document_id: draft).handlers()["draft.reconnect_connection"]

    try:
        handler(command, SimpleNamespace(network=None), Transaction())
    except RuntimeError as exc:
        assert "activation generation is stale" in str(exc)
    else:
        raise AssertionError("stale project generation must be rejected")

    assert draft.connections[0] is original
    assert draft.connections[0].target == target


def test_draft_reconnect_rejects_duplicate_endpoint_pair_without_mutation():
    draft = DraftNetwork("project-1", 1)
    source, target, replacement = map(_junction, ("J30", "J31", "J32"))
    original = DraftConnection("draft-wire-original", source, target)
    duplicate = DraftConnection("draft-wire-duplicate", source, replacement)
    draft.add_connection(original)
    draft.add_connection(duplicate)
    command = ReconnectDraftConnectionCommand(
        connection_id=original.connection_id,
        expected_source=source.to_dict(),
        expected_target=target.to_dict(),
        end="target",
        replacement_endpoint=replacement.to_dict(),
        project_id="project-1",
        activation_generation=1,
        document_id="document-1",
    )
    handler = DraftCommandHandlers(lambda document_id: draft).handlers()["draft.reconnect_connection"]

    try:
        handler(command, SimpleNamespace(network=None), Transaction())
    except ValueError as exc:
        assert "duplicate endpoint pair" in str(exc)
    else:
        raise AssertionError("duplicate endpoint pair must be rejected")

    assert draft.connections[0] is original
    assert draft.connections[0].target == target


def test_reconnect_command_carries_project_generation_fence():
    source, target, replacement = map(_junction, ("J40", "J41", "J42"))
    command = ReconnectDraftConnectionCommand(
        connection_id="draft-wire-fenced",
        expected_source=source.to_dict(),
        expected_target=target.to_dict(),
        end="source",
        replacement_endpoint=replacement.to_dict(),
        project_id="project-1",
        activation_generation=7,
        document_id="document-1",
    )
    assert command.payload["project_id"] == "project-1"
    assert command.payload["activation_generation"] == 7


def test_reconnect_command_publishes_draft_changed_for_canvas_refresh():
    from core.application.application import Application
    from core.application.events import DraftChanged
    from core.application.results import ApplicationResult

    source, target, replacement = map(_junction, ("J50", "J51", "J52"))
    command = ReconnectDraftConnectionCommand(
        connection_id="draft-wire-event",
        expected_source=source.to_dict(),
        expected_target=target.to_dict(),
        end="target",
        replacement_endpoint=replacement.to_dict(),
        project_id="project-1",
        activation_generation=1,
        document_id="document-1",
    )
    events = []
    app = Application.__new__(Application)
    app._event_bus = SimpleNamespace(publish=events.append)
    app._project_scope_metadata = lambda: {}
    result = ApplicationResult.success_result(
        value={"connection_id": "draft-wire-event"},
        message="reconnected",
        metadata={"connection_id": "draft-wire-event"},
    )

    app._publish_semantic_events(command, result, operation="execute")

    assert len(events) == 1
    assert isinstance(events[0], DraftChanged)

 
def test_draft_reconnect_can_replace_source_and_preserve_target_and_route():
    draft = DraftNetwork("project-1", 1)
    source, target, replacement = map(_junction, ("J60", "J61", "J62"))
    original = DraftConnection(
        "draft-wire-source-end",
        source,
        target,
        route={"ownership": "engineer", "points": ((5.0, 7.0),)},
        layer_id="control",
    )
    draft.add_connection(original)
    command = ReconnectDraftConnectionCommand(
        connection_id=original.connection_id,
        expected_source=source.to_dict(),
        expected_target=target.to_dict(),
        end="source",
        replacement_endpoint=replacement.to_dict(),
        project_id="project-1",
        activation_generation=1,
        document_id="document-1",
    )
    transaction = Transaction()
    handler = DraftCommandHandlers(lambda document_id: draft).handlers()["draft.reconnect_connection"]
    result = handler(command, SimpleNamespace(network=None), transaction)

    assert result.success
    updated = draft.connections[0]
    assert updated.source == replacement
    assert updated.target == target
    assert updated.connection_id == original.connection_id
    assert dict(updated.route) == dict(original.route)
    assert updated.layer_id == "control"


def test_draft_reconnect_rejects_same_endpoint_noop_without_mutation():
    draft = DraftNetwork("project-1", 1)
    source, target = map(_junction, ("J70", "J71"))
    original = DraftConnection("draft-wire-noop", source, target)
    draft.add_connection(original)
    command = ReconnectDraftConnectionCommand(
        connection_id=original.connection_id,
        expected_source=source.to_dict(),
        expected_target=target.to_dict(),
        end="source",
        replacement_endpoint=source.to_dict(),
        project_id="project-1",
        activation_generation=1,
        document_id="document-1",
    )
    handler = DraftCommandHandlers(lambda document_id: draft).handlers()["draft.reconnect_connection"]

    try:
        handler(command, SimpleNamespace(network=None), Transaction())
    except ValueError as exc:
        assert "must differ from the existing endpoint" in str(exc)
    else:
        raise AssertionError("no-op reconnect must be rejected")

    assert draft.connections[0] is original


def test_draft_reconnect_rejects_core_endpoint_without_active_network():
    draft = DraftNetwork("project-1", 1)
    source, target, replacement = map(_junction, ("J80", "J81", "J82"))
    original = DraftConnection("draft-wire-no-core-network", source, target)
    draft.add_connection(original)
    command = ReconnectDraftConnectionCommand(
        connection_id=original.connection_id,
        expected_source=source.to_dict(),
        expected_target=target.to_dict(),
        end="target",
        replacement_endpoint=replacement.to_dict(),
        project_id="project-1",
        activation_generation=1,
        document_id="document-1",
    )
    handler = DraftCommandHandlers(lambda document_id: draft).handlers()["draft.reconnect_connection"]

    try:
        handler(command, SimpleNamespace(network=None), Transaction())
    except RuntimeError as exc:
        assert "active Core Network" in str(exc)
    else:
        raise AssertionError("Core endpoint reconnect without active Network must be rejected")

    assert draft.connections[0] is original


def test_draft_connection_rejects_non_simple_wire_kinds_and_normalizes_supported_kind():
    source, target = map(_junction, ("J-kind-source", "J-kind-target"))

    for unsupported_kind in ("line", "cable", "transmission_line", "unknown"):
        try:
            DraftConnection(
                "draft-wire-invalid-kind",
                source,
                target,
                connection_kind=unsupported_kind,
            )
        except ValueError as exc:
            assert "only a Simple Wire" in str(exc)
        else:
            raise AssertionError(
                f"unsupported DraftConnection kind {unsupported_kind!r} should be rejected"
            )

    supported = DraftConnection(
        "draft-wire-normalized-kind",
        source,
        target,
        connection_kind=" Simple_Wire ",
    )
    assert supported.connection_kind == "simple_wire"
