"""Immutable Application commands for physical temperature-sensor lifecycle."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID, uuid4

from core.model import EndpointReference
from ..command import Command

CREATE_RTD = "model.create_rtd"
UPDATE_RTD = "model.update_rtd"
DELETE_RTD = "model.delete_rtd"
CREATE_THERMOCOUPLE = "model.create_thermocouple"
UPDATE_THERMOCOUPLE = "model.update_thermocouple"
DELETE_THERMOCOUPLE = "model.delete_thermocouple"


def _identity(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")
    return value.strip()


def _endpoints(values: Mapping[str, EndpointReference | None] | None) -> dict[str, EndpointReference | None]:
    if values is None:
        return {}
    if not isinstance(values, Mapping):
        raise TypeError("endpoints must be a mapping of terminal roles to EndpointReference values.")
    result = dict(values)
    if any(value is not None and not isinstance(value, EndpointReference) for value in result.values()):
        raise TypeError("Every non-empty sensor endpoint must be an EndpointReference.")
    return result


class CreateRTDCommand(Command):
    def __init__(self, *, rtd_id: str, name: str = "", wiring_configuration: str = "3_WIRE",
                 in_service: bool = True, endpoints: Mapping[str, EndpointReference | None] | None = None,
                 equipment_incarnation_id: str | None = None, command_id: UUID | None = None,
                 correlation_id: UUID | None = None, causation_id: UUID | None = None):
        if not isinstance(in_service, bool):
            raise TypeError("in_service must be bool.")
        super().__init__(command_type=CREATE_RTD, payload={
            "rtd_id": _identity(rtd_id, "rtd_id"), "name": name,
            "wiring_configuration": wiring_configuration, "in_service": in_service,
            "endpoints": _endpoints(endpoints),
            "equipment_incarnation_id": equipment_incarnation_id or str(uuid4()),
        }, command_id=command_id or uuid4(), correlation_id=correlation_id, causation_id=causation_id)


class UpdateRTDCommand(Command):
    def __init__(self, *, rtd_id: str, name: str | None = None, in_service: bool | None = None,
                 command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None):
        if name is None and in_service is None:
            raise ValueError("UpdateRTDCommand requires name or in_service.")
        super().__init__(command_type=UPDATE_RTD, payload={"rtd_id": _identity(rtd_id, "rtd_id"), "name": name, "in_service": in_service},
                         command_id=command_id or uuid4(), correlation_id=correlation_id, causation_id=causation_id)


class DeleteRTDCommand(Command):
    def __init__(self, *, rtd_id: str, command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None):
        super().__init__(command_type=DELETE_RTD, payload={"rtd_id": _identity(rtd_id, "rtd_id")},
                         command_id=command_id or uuid4(), correlation_id=correlation_id, causation_id=causation_id)


class CreateThermocoupleCommand(Command):
    def __init__(self, *, thermocouple_id: str, name: str = "", thermocouple_type: str = "K",
                 in_service: bool = True, positive_endpoint: EndpointReference | None = None,
                 negative_endpoint: EndpointReference | None = None, equipment_incarnation_id: str | None = None,
                 command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None):
        if not isinstance(in_service, bool):
            raise TypeError("in_service must be bool.")
        for endpoint in (positive_endpoint, negative_endpoint):
            if endpoint is not None and not isinstance(endpoint, EndpointReference):
                raise TypeError("Thermocouple endpoints must be EndpointReference values.")
        super().__init__(command_type=CREATE_THERMOCOUPLE, payload={
            "thermocouple_id": _identity(thermocouple_id, "thermocouple_id"), "name": name,
            "thermocouple_type": thermocouple_type, "in_service": in_service,
            "positive_endpoint": positive_endpoint, "negative_endpoint": negative_endpoint,
            "equipment_incarnation_id": equipment_incarnation_id or str(uuid4()),
        }, command_id=command_id or uuid4(), correlation_id=correlation_id, causation_id=causation_id)


class UpdateThermocoupleCommand(Command):
    def __init__(self, *, thermocouple_id: str, name: str | None = None, in_service: bool | None = None,
                 command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None):
        if name is None and in_service is None:
            raise ValueError("UpdateThermocoupleCommand requires name or in_service.")
        super().__init__(command_type=UPDATE_THERMOCOUPLE, payload={
            "thermocouple_id": _identity(thermocouple_id, "thermocouple_id"), "name": name, "in_service": in_service,
        }, command_id=command_id or uuid4(), correlation_id=correlation_id, causation_id=causation_id)


class DeleteThermocoupleCommand(Command):
    def __init__(self, *, thermocouple_id: str, command_id: UUID | None = None, correlation_id: UUID | None = None, causation_id: UUID | None = None):
        super().__init__(command_type=DELETE_THERMOCOUPLE, payload={
            "thermocouple_id": _identity(thermocouple_id, "thermocouple_id"),
        }, command_id=command_id or uuid4(), correlation_id=correlation_id, causation_id=causation_id)


__all__ = [
    "CREATE_RTD", "UPDATE_RTD", "DELETE_RTD", "CREATE_THERMOCOUPLE", "UPDATE_THERMOCOUPLE", "DELETE_THERMOCOUPLE",
    "CreateRTDCommand", "UpdateRTDCommand", "DeleteRTDCommand",
    "CreateThermocoupleCommand", "UpdateThermocoupleCommand", "DeleteThermocoupleCommand",
]
