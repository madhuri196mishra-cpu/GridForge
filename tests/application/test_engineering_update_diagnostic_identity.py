from types import SimpleNamespace
from uuid import uuid4

import pytest

from core.application import engineering_configuration as configuration
from core.application.errors import ValidationError
from core.application.command import Command
from core.application.bootstrap import _execute_engineering_update_batch
from core.application.command_manager import CommandManager


class _UpdateBusCommand:
    def __init__(self, bus_id, name=None, voltage_kv=None):
        self.bus_id = bus_id
        self.name = name
        self.voltage_kv = voltage_kv


class _CreationDefinition:
    equipment_type = "bus"
    parameter_definitions = (
        SimpleNamespace(parameter_id="name"),
        SimpleNamespace(parameter_id="voltage_kv"),
    )
    parameter_mapping = {}

    def validate_updates(self, values):
        errors = []
        if values.get("name") == "invalid":
            errors.append("Name: invalid value")
        if values.get("voltage_kv") == -1:
            errors.append("Nominal voltage: must be positive")
        return tuple(errors)


@pytest.fixture
def preparer(monkeypatch):
    monkeypatch.setattr(
        configuration,
        "creation_definition_for",
        lambda _equipment_type: _CreationDefinition(),
    )
    monkeypatch.setitem(
        configuration._UPDATE_COMMANDS,
        "bus",
        (_UpdateBusCommand, "bus_id"),
    )
    return configuration.EngineeringUpdatePreparer


def test_canonical_parameter_rejection_carries_exact_equipment_and_parameter(preparer):
    intent = SimpleNamespace(
        element_type="bus",
        element_id="BUS-17",
        values={"name": "invalid"},
    )

    with pytest.raises(ValidationError) as captured:
        preparer.prepare(intent)

    error = captured.value
    assert error.code == "INVALID_ENGINEERING_UPDATE_PARAMETERS"
    assert error.category == "validation"
    assert error.details["equipment_id"] == "BUS-17"
    assert error.details["object_id"] == "BUS-17"
    assert error.details["equipment_type"] == "bus"
    assert error.details["parameter_ids"] == ("name",)
    assert error.details["parameter_id"] == "name"


def test_multiple_invalid_parameters_do_not_claim_a_single_field(preparer):
    intent = SimpleNamespace(
        element_type="bus",
        element_id="BUS-18",
        values={"name": "invalid", "voltage_kv": -1},
    )

    with pytest.raises(ValidationError) as captured:
        preparer.prepare(intent)

    error = captured.value
    assert error.details["equipment_id"] == "BUS-18"
    assert error.details["parameter_ids"] == ("name", "voltage_kv")
    assert "parameter_id" not in error.details


def test_batch_preparation_preserves_rejected_equipment_and_parameter_identity(preparer):
    intents = (
        SimpleNamespace(element_type="bus", element_id="BUS-19", values={"name": "valid"}),
        SimpleNamespace(element_type="bus", element_id="BUS-20", values={"name": "invalid"}),
    )

    with pytest.raises(ValidationError) as captured:
        preparer.prepare_batch(intents)

    error = captured.value
    assert error.code == "INVALID_ENGINEERING_UPDATE_PARAMETERS"
    assert error.details["equipment_id"] == "BUS-20"
    assert error.details["parameter_id"] == "name"
    assert error.details["parameter_ids"] == ("name",)
    assert error.details["batch_index"] == 1



class UpdateBusCommand(Command):
    def __init__(self, bus_id):
        super().__init__(
            command_type="model.update_bus",
            payload={"bus_id": bus_id},
            command_id=uuid4(),
        )


class _ChildCommandManager:
    def __init__(self, failure):
        self.failure = failure
        self.executed = []

    def execute_in_transaction(self, child, transaction):
        self.executed.append(child)
        if len(self.executed) == 2:
            raise self.failure


def test_batch_handler_preserves_child_application_diagnostic_identity():
    diagnostic = ValidationError(
        code="INVALID_ENGINEERING_UPDATE_PARAMETERS",
        message="Bus nominal voltage is invalid.",
        details={
            "equipment_id": "BUS-22",
            "object_id": "BUS-22",
            "equipment_type": "bus",
            "parameter_ids": ("voltage_kv",),
            "parameter_id": "voltage_kv",
        },
    )
    manager = _ChildCommandManager(diagnostic)
    command = Command(
        command_type="application.engineering_update_batch",
        payload={"commands": (UpdateBusCommand("BUS-21"), UpdateBusCommand("BUS-22"))},
        command_id=uuid4(),
    )

    with pytest.raises(ValidationError) as captured:
        _execute_engineering_update_batch(command, manager, object())

    assert captured.value is diagnostic
    assert captured.value.code == "INVALID_ENGINEERING_UPDATE_PARAMETERS"
    assert captured.value.details["equipment_id"] == "BUS-22"
    assert captured.value.details["parameter_id"] == "voltage_kv"
    assert len(manager.executed) == 2


def test_batch_handler_keeps_unexpected_child_failure_wrapping():
    manager = _ChildCommandManager(RuntimeError("unexpected handler defect"))
    command = Command(
        command_type="application.engineering_update_batch",
        payload={"commands": (UpdateBusCommand("BUS-23"), UpdateBusCommand("BUS-24"))},
        command_id=uuid4(),
    )

    with pytest.raises(ValueError, match="BUS-24") as captured:
        _execute_engineering_update_batch(command, manager, object())

    assert isinstance(captured.value.__cause__, RuntimeError)



def test_real_command_manager_rolls_back_prior_batch_mutation_and_preserves_diagnostic():
    state = []

    def update_bus_handler(child, _context, transaction):
        bus_id = child.payload["bus_id"]
        if bus_id == "BUS-26":
            raise ValidationError(
                code="INVALID_ENGINEERING_UPDATE_PARAMETERS",
                message="Bus voltage is invalid.",
                details={
                    "equipment_id": bus_id,
                    "object_id": bus_id,
                    "equipment_type": "bus",
                    "parameter_ids": ("voltage_kv",),
                    "parameter_id": "voltage_kv",
                },
            )
        transaction.record_undo(lambda: state.remove(bus_id))
        state.append(bus_id)
        from core.application.results import ApplicationResult
        return ApplicationResult.success_result(message="Updated.")

    manager = CommandManager(
        context=object(),
        handlers={"model.update_bus": update_bus_handler},
    )
    manager.register_handler(
        "application.engineering_update_batch",
        lambda command, _context, transaction: _execute_engineering_update_batch(
            command, manager, transaction
        ),
    )
    batch = Command(
        command_type="application.engineering_update_batch",
        payload={
            "commands": (
                UpdateBusCommand("BUS-25"),
                UpdateBusCommand("BUS-26"),
            )
        },
        command_id=uuid4(),
    )

    with pytest.raises(ValidationError) as captured:
        manager.execute(batch)

    assert state == []
    assert captured.value.code == "INVALID_ENGINEERING_UPDATE_PARAMETERS"
    assert captured.value.details["equipment_id"] == "BUS-26"
    assert captured.value.details["parameter_id"] == "voltage_kv"



def test_batch_handler_accepts_canonical_ct_pt_and_cvt_update_commands():
    from core.application.results import ApplicationResult

    class UpdateCurrentTransformerCommand(Command):
        def __init__(self):
            super().__init__(
                command_type="model.update_current_transformer",
                payload={"transformer_id": "CT-1"},
                command_id=uuid4(),
            )

    class UpdatePTCommand(Command):
        def __init__(self):
            super().__init__(
                command_type="model.update_potential_transformer",
                payload={"pt_id": "PT-1"},
                command_id=uuid4(),
            )

    class UpdateCapacitiveVoltageTransformerCommand(Command):
        def __init__(self):
            super().__init__(
                command_type="model.update_capacitive_voltage_transformer",
                payload={"transformer_id": "CVT-1"},
                command_id=uuid4(),
            )

    class _AcceptingManager:
        def __init__(self):
            self.executed = []

        def execute_in_transaction(self, child, transaction):
            self.executed.append(child)
            return ApplicationResult.success_result(message="Updated.")

    manager = _AcceptingManager()
    batch = Command(
        command_type="application.engineering_update_batch",
        payload={
            "commands": (
                UpdateCurrentTransformerCommand(),
                UpdatePTCommand(),
                UpdateCapacitiveVoltageTransformerCommand(),
            )
        },
        command_id=uuid4(),
    )

    result = _execute_engineering_update_batch(batch, manager, object())

    assert result.success is True
    assert [child.payload for child in manager.executed] == [
        {"transformer_id": "CT-1"},
        {"pt_id": "PT-1"},
        {"transformer_id": "CVT-1"},
    ]
