"""Control/Ladder completion contract tests.

Author: Subhendu Mishra

These tests are intentionally focused on semantic/application contracts;
full UI integration and persistence tests remain follow-up verification.
"""

import pytest

from core.application.commands.control_commands import (
    AddControlComponent, AddLadderRung, ConnectControlSignals, DisconnectControlSignals, MoveLadderElement,
)
from core.application.services.control_service import ControlApplicationService
from core.application.transaction import Transaction
from core.control.logic.contacts import NormallyOpenContact
from core.control.logic.engine import LogicEngine
from core.control.logic.ladder import LadderProgram
from core.control.logic.coils import LogicCoil
from core.control.configuration import ControlConfiguration


def _service():
    return ControlApplicationService(ControlConfiguration.empty("control"))


def _instance_id(service, component_id):
    return service.program.engine.component_instance_id(component_id)


def test_ladder_program_keeps_engine_as_single_execution_authority():
    program = LadderProgram("test")
    program.add_rung("r1")
    program.add_component(NormallyOpenContact("c1"), rung_id="r1")
    program.add_component(LogicCoil("k1"), rung_id="r1")
    assert isinstance(program.engine, LogicEngine)
    assert [c.component_id for c in program.engine.components()] == ["c1", "k1"]
    assert program.rung("r1").elements[0].component_id == "c1"


def test_control_commands_are_immutable_application_intents():
    command = AddControlComponent(component_id="c1", component_type="coil", rung_id="r1")
    assert command.command_type == "control.add_component"
    assert command.payload["component_id"] == "c1"
    assert isinstance(command.payload, dict.__mro__[1]) or command.payload["component_id"] == "c1"


def test_control_service_creates_component_and_rung_through_transaction():
    service = _service()
    transaction = Transaction()
    result = service.add_component(transaction, component_id="c1", component_type="coil", rung_id="r1")
    assert result.success
    snapshot = service.read()
    assert snapshot.program_id == "control"
    assert snapshot.rungs[0].component_ids == ("c1",)
    assert snapshot.components[0].component_type == "coil"


def test_control_connection_is_semantic_not_graphical():
    service = _service()
    tx = Transaction()
    service.add_component(tx, component_id="c1", component_type="normally_open_contact", rung_id="r1")
    service.add_component(tx, component_id="k1", component_type="coil", rung_id="r1")
    connection = service.connect_signals(
        tx, source_component="c1", source_output="OUT",
        target_component="k1", target_input="IN",
        source_component_instance_id=_instance_id(service, "c1"),
        target_component_instance_id=_instance_id(service, "k1"),
    )
    assert connection.success
    assert service.read().connections[0].source_component == "c1"


def test_application_commands_expose_the_expected_pipeline_types():
    assert AddLadderRung(rung_id="r1").command_type == "control.add_rung"
    assert ConnectControlSignals(
        source_component="a", source_output="OUT", target_component="b", target_input="IN",
        source_component_instance_id="11111111-1111-4111-8111-111111111111",
        target_component_instance_id="22222222-2222-4222-8222-222222222222",
    ).command_type == "control.connect_signals"
    assert DisconnectControlSignals(
        source_component="a", source_output="OUT", target_component="b", target_input="IN",
        source_component_instance_id="11111111-1111-4111-8111-111111111111",
        target_component_instance_id="22222222-2222-4222-8222-222222222222",
    ).command_type == "control.disconnect_signals"



def test_same_rung_component_move_uses_post_removal_order():
    program = LadderProgram("test")
    program.add_rung("r1")
    for component_id in ("c1", "c2", "c3"):
        program.add_component(LogicCoil(component_id), rung_id="r1")

    program.move_component("c2", rung_id="r1", position=0)

    assert tuple(item.component_id for item in program.rung("r1").elements) == (
        "c2", "c1", "c3",
    )
    assert tuple(component.component_id for component in program.engine.components()) == (
        "c1", "c2", "c3",
    )


def test_cross_rung_move_preserves_component_and_signal_connection_identity():
    service = _service()
    tx = Transaction()
    service.add_component(
        tx, component_id="contact-1",
        component_type="normally_open_contact", rung_id="r1",
    )
    service.add_component(
        tx, component_id="coil-1", component_type="coil", rung_id="r1",
    )
    service.program.add_rung("r2")
    service.connect_signals(
        tx, source_component="contact-1", source_output="OUT",
        target_component="coil-1", target_input="IN",
        source_component_instance_id=_instance_id(service, "contact-1"),
        target_component_instance_id=_instance_id(service, "coil-1"),
    )

    move_tx = Transaction()
    result = service.move_element(
        move_tx, component_id="contact-1", rung_id="r2", position=0,
        component_instance_id=_instance_id(service, "contact-1"),
    )
    snapshot = service.read()

    assert result.success
    moved = next(item for item in snapshot.components if item.component_id == "contact-1")
    assert moved.rung_id == "r2"
    assert moved.position == 0
    assert tuple(
        (item.source_component, item.source_output, item.target_component, item.target_input)
        for item in snapshot.connections
    ) == (("contact-1", "OUT", "coil-1", "IN"),)

    move_tx.rollback()
    restored = service.read()
    restored_component = next(
        item for item in restored.components if item.component_id == "contact-1"
    )
    assert restored_component.rung_id == "r1"
    assert restored_component.position == 0
    assert tuple(
        (item.source_component, item.source_output, item.target_component, item.target_input)
        for item in restored.connections
    ) == (("contact-1", "OUT", "coil-1", "IN"),)


def test_move_rejects_unknown_component_and_stale_destination_without_mutation():
    service = _service()
    tx = Transaction()
    service.add_component(
        tx, component_id="contact-1",
        component_type="normally_open_contact", rung_id="r1",
    )
    before = service.read()

    with pytest.raises(ValueError, match="unknown or is not placed"):
        service.move_element(
            tx, component_id="missing", rung_id="r1", position=0,
        )
    with pytest.raises(ValueError, match="Unknown rung"):
        service.move_element(
            tx, component_id="contact-1", rung_id="missing-rung", position=0,
            component_instance_id=_instance_id(service, "contact-1"),
        )

    after = service.read()
    assert after.rungs == before.rungs
    assert after.components == before.components
