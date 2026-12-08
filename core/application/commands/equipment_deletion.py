"""Shared Application command capability for semantic Core equipment deletion.

This registry contains only equipment types with an existing typed delete
command contract. Missing entries are intentionally unsupported; callers must
not fall back to deleting a graphics item or mutating Core directly.
"""
from __future__ import annotations

from typing import Callable

from .model_commands import (
    DeleteBusCommand, DeleteGridCommand, DeleteGeneratorCommand, DeleteLoadCommand,
    DeleteShuntCommand, DeleteLineCommand, DeleteTransformerCommand,
    DeleteCableCommand, DeleteSwitchCommand, DeleteDisconnectorCommand,
    DeleteFuseCommand,
)
from .breaker_commands import DeleteBreakerCommand
from .battery_commands import DeleteBatteryCommand
from .capacitor_commands import DeleteCapacitorCommand
from .measurement_commands import (
    DeleteCurrentTransformerCommand,
    DeleteCapacitiveVoltageTransformerCommand,
)
from .pt_commands import DeletePTCommand
from .relay_commands import DeleteRelayCommand
from .motor_commands import DeleteMotorCommand
from .synchronous_machine_commands import DeleteSynchronousMachineCommand
from .reactor_commands import DeleteReactorCommand
from .solar_commands import DeleteSolarCommand


# element_type -> (typed command constructor, payload identity keyword)
_DELETE_CAPABILITIES: dict[str, tuple[Callable[..., object], str]] = {
    "BUS": (DeleteBusCommand, "bus_id"),
    "GRID": (DeleteGridCommand, "grid_id"),
    "GENERATOR": (DeleteGeneratorCommand, "generator_id"),
    "LOAD": (DeleteLoadCommand, "load_id"),
    "SHUNT": (DeleteShuntCommand, "shunt_id"),
    "LINE": (DeleteLineCommand, "line_id"),
    "TRANSFORMER": (DeleteTransformerCommand, "transformer_id"),
    "CABLE": (DeleteCableCommand, "cable_id"),
    "SWITCH": (DeleteSwitchCommand, "switch_id"),
    "BREAKER": (DeleteBreakerCommand, "breaker_id"),
    "DISCONNECTOR": (DeleteDisconnectorCommand, "disconnector_id"),
    "FUSE": (DeleteFuseCommand, "fuse_id"),
    "BATTERY": (DeleteBatteryCommand, "battery_id"),
    "CAPACITOR": (DeleteCapacitorCommand, "capacitor_id"),
    "CURRENT_TRANSFORMER": (DeleteCurrentTransformerCommand, "transformer_id"),
    "POTENTIAL_TRANSFORMER": (DeletePTCommand, "pt_id"),
    "PT": (DeletePTCommand, "pt_id"),
    "CAPACITIVE_VOLTAGE_TRANSFORMER": (DeleteCapacitiveVoltageTransformerCommand, "transformer_id"),
    "CVT": (DeleteCapacitiveVoltageTransformerCommand, "transformer_id"),
    "MOTOR": (DeleteMotorCommand, "motor_id"),
    "SYNCHRONOUS_MACHINE": (
        DeleteSynchronousMachineCommand,
        "synchronous_machine_id",
    ),
    "REACTOR": (DeleteReactorCommand, "reactor_id"),
    "SOLAR": (DeleteSolarCommand, "solar_id"),
    "RELAY": (DeleteRelayCommand, "relay_id"),
}


def normalize_equipment_type(element_type: object) -> str:
    return str(element_type or "").strip().replace("-", "_").replace(" ", "_").upper()


def supports_equipment_delete(element_type: object) -> bool:
    """Whether an existing typed Application delete command is registered."""
    return normalize_equipment_type(element_type) in _DELETE_CAPABILITIES


def create_equipment_delete_command(element_type: object, object_id: str):
    """Build the typed delete intent or raise a precise unsupported-capability error."""
    normalized = normalize_equipment_type(element_type)
    if not isinstance(object_id, str) or not object_id.strip():
        raise ValueError("Equipment deletion requires a non-empty canonical object ID.")
    capability = _DELETE_CAPABILITIES.get(normalized)
    if capability is None:
        raise ValueError(
            f"Semantic deletion is not available for Core equipment type {normalized or '<unknown>'}."
        )
    command_type, identity_keyword = capability
    return command_type(**{identity_keyword: object_id.strip()})


def supported_equipment_delete_types() -> frozenset[str]:
    """Return the canonical set of equipment types with typed delete intents."""
    return frozenset(_DELETE_CAPABILITIES)
