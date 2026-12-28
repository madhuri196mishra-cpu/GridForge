from types import SimpleNamespace

import pytest

from core.application.endpoint_resolver import EndpointResolver
from core.application.services.electrical_connection_service import ElectricalConnectionService
from core.application.transaction import Transaction
from core.application.errors import ValidationError


class _Reference:
    def __init__(self, identity):
        self.identity = identity

    def to_mapping(self):
        return {"identity": self.identity}


class _Terminal:
    def __init__(self, endpoint):
        self.endpoint = endpoint

    def attach(self, endpoint):
        self.endpoint = endpoint

    def detach(self):
        self.endpoint = None


class _Network:
    def __init__(self):
        self.invalidation_calls = 0

    def invalidate_topology(self):
        self.invalidation_calls += 1
        if self.invalidation_calls == 1:
            raise RuntimeError("topology invalidation failed after terminal mutation")


@pytest.mark.parametrize("operation", ["connect", "disconnect"])
def test_terminal_mutation_is_compensated_when_topology_invalidation_fails(
    monkeypatch, operation
):
    previous_endpoint = object()
    target_endpoint = object()
    original_endpoint = previous_endpoint if operation == "disconnect" else None
    terminal = _Terminal(original_endpoint)
    network = _Network()
    context = SimpleNamespace(network=network)
    terminal_ref = _Reference("equipment:terminal")
    target_ref = _Reference("bus:target")
    command = SimpleNamespace(
        payload={
            "terminal": terminal_ref,
            "target": target_ref,
            "expected_target": None,
        }
    )
    monkeypatch.setattr(
        ElectricalConnectionService,
        "_resolve_terminal",
        staticmethod(lambda _context, _reference: terminal),
    )
    monkeypatch.setattr(
        EndpointResolver,
        "resolve",
        staticmethod(lambda _context, _reference: target_endpoint),
    )

    service = ElectricalConnectionService()
    transaction = Transaction()

    with pytest.raises(RuntimeError, match="topology invalidation failed"):
        if operation == "connect":
            service._connect(command, context, transaction, operation="connect")
        else:
            service._disconnect(command, context, transaction)

    # The inverse exists even though invalidation raised after attach/detach.
    assert transaction.undo_count == 1
    transaction.rollback()
    assert terminal.endpoint is original_endpoint
    assert transaction.rolled_back


def test_connect_rejects_replacing_an_existing_endpoint_without_reconnect(monkeypatch):
    previous_endpoint = object()
    requested_endpoint = object()
    terminal = _Terminal(previous_endpoint)
    context = SimpleNamespace(network=SimpleNamespace(invalidate_topology=lambda: None))
    terminal_ref = SimpleNamespace(
        object_id="equipment-1",
        terminal_role="from",
        to_mapping=lambda: {"object_id": "equipment-1", "terminal_role": "from"},
    )
    target_ref = _Reference("bus-2")
    command = SimpleNamespace(payload={"terminal": terminal_ref, "target": target_ref})
    monkeypatch.setattr(
        ElectricalConnectionService,
        "_resolve_terminal",
        staticmethod(lambda _context, _reference: terminal),
    )
    monkeypatch.setattr(
        EndpointResolver,
        "resolve",
        staticmethod(lambda _context, _reference: requested_endpoint),
    )

    transaction = Transaction()
    with pytest.raises(ValidationError) as error:
        ElectricalConnectionService()._connect(
            command, context, transaction, operation="connect"
        )

    assert error.value.code == "TERMINAL_ALREADY_CONNECTED"
    assert terminal.endpoint is previous_endpoint
    assert transaction.undo_count == 0


def test_reconnect_explicitly_replaces_an_existing_terminal_endpoint(monkeypatch):
    previous_endpoint = object()
    requested_endpoint = object()
    terminal = _Terminal(previous_endpoint)
    network = SimpleNamespace(invalidate_topology=lambda: None)
    context = SimpleNamespace(network=network)
    terminal_ref = SimpleNamespace(
        object_id="equipment-1",
        terminal_role="from",
        to_mapping=lambda: {"object_id": "equipment-1", "terminal_role": "from"},
    )
    target_ref = _Reference("bus-2")
    command = SimpleNamespace(payload={"terminal": terminal_ref, "target": target_ref})
    monkeypatch.setattr(
        ElectricalConnectionService,
        "_resolve_terminal",
        staticmethod(lambda _context, _reference: terminal),
    )
    monkeypatch.setattr(
        EndpointResolver,
        "resolve",
        staticmethod(lambda _context, _reference: requested_endpoint),
    )

    transaction = Transaction()
    result = ElectricalConnectionService()._connect(
        command, context, transaction, operation="reconnect"
    )

    assert terminal.endpoint is requested_endpoint
    assert transaction.undo_count == 1
    assert result.metadata["connection_operation"] == "reconnect"
    transaction.rollback()
    assert terminal.endpoint is previous_endpoint
