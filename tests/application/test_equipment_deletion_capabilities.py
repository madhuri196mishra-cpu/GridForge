"""Regression coverage for the shared semantic equipment-delete capability registry."""

from core.application.commands.equipment_deletion import (
    create_equipment_delete_command,
    supports_equipment_delete,
    supported_equipment_delete_types,
)
from core.application.commands.motor_commands import DeleteMotorCommand
from core.application.commands.synchronous_machine_commands import (
    DeleteSynchronousMachineCommand,
)
from core.application.commands.reactor_commands import DeleteReactorCommand
from core.application.commands.solar_commands import DeleteSolarCommand


def test_remaining_sld_palette_equipment_have_typed_delete_capabilities():
    expected = {
        "MOTOR": (DeleteMotorCommand, "motor_id"),
        "SYNCHRONOUS_MACHINE": (
            DeleteSynchronousMachineCommand,
            "synchronous_machine_id",
        ),
        "REACTOR": (DeleteReactorCommand, "reactor_id"),
        "SOLAR": (DeleteSolarCommand, "solar_id"),
    }

    supported = supported_equipment_delete_types()
    for equipment_type, (command_type, identity_field) in expected.items():
        assert equipment_type in supported
        assert supports_equipment_delete(equipment_type.lower())
        command = create_equipment_delete_command(equipment_type, "equipment-1")
        assert isinstance(command, command_type)
        assert command.payload[identity_field] == "equipment-1"
