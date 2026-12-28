"""Application service regressions for Control signal connection lifecycle."""

from core.application.services.control_service import ControlApplicationService
from core.control.configuration import ControlConfiguration
from core.control.logic.coils import LogicCoil
from core.control.logic.ladder import LadderProgram


class _UndoJournal:
    def __init__(self):
        self.callbacks = []

    def record_undo(self, callback):
        self.callbacks.append(callback)


def _service_with_two_coils():
    program = LadderProgram("control-connections")
    program.add_rung("rung-1")
    program.add_component(LogicCoil("source"), rung_id="rung-1")
    program.add_component(LogicCoil("target"), rung_id="rung-1")
    return ControlApplicationService(
        ControlConfiguration(project_id="PROJECT-CTL-06", program=program)
    )


def _connection_payload(service):
    return {
        "source_component": "source",
        "source_output": "OUT",
        "target_component": "target",
        "target_input": "IN",
        "source_component_instance_id": service.program.engine.component_instance_id("source"),
        "target_component_instance_id": service.program.engine.component_instance_id("target"),
    }


def test_exact_duplicate_connection_does_not_register_destructive_undo():
    service = _service_with_two_coils()
    first_transaction = _UndoJournal()
    duplicate_transaction = _UndoJournal()

    first = service.connect_signals(first_transaction, **_connection_payload(service))
    duplicate = service.connect_signals(
        duplicate_transaction, **_connection_payload(service)
    )

    assert first.success
    assert duplicate.success
    assert duplicate.metadata["already_exists"] is True
    assert len(first_transaction.callbacks) == 1
    assert duplicate_transaction.callbacks == []
    assert service.program.engine.connections() == (first.value,)

    first_transaction.callbacks[0]()
    assert service.program.engine.connections() == ()


def test_disconnect_undo_restores_exact_connection():
    service = _service_with_two_coils()
    created = service.connect_signals(_UndoJournal(), **_connection_payload(service))
    transaction = _UndoJournal()

    removed = service.disconnect_signals(transaction, **_connection_payload(service))

    assert created.success
    assert removed.success
    assert service.program.engine.connections() == ()
    assert len(transaction.callbacks) == 1

    transaction.callbacks[0]()
    assert service.program.engine.connections() == (created.value,)
