# Author: Subhendu Mishra
"""Immutable Application commands for project-scoped protection configuration."""

from __future__ import annotations

from typing import Any, Mapping
from uuid import UUID, uuid4

from core.protection.project_configuration import (
    DifferentialProtectionSchemeConfiguration,
    ProtectionFunctionConfiguration,
    ProtectionZoneConfiguration,
)
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding
from core.protection.instrument_commissioning import ProtectionInstrumentCommissioning

from ..command import Command

CREATE_PROTECTION_CONFIGURATION = "protection.create_configuration"
UPDATE_PROTECTION_CONFIGURATION = "protection.update_configuration"
DELETE_PROTECTION_CONFIGURATION = "protection.delete_configuration"
BIND_PROTECTION_MEASUREMENT = "protection.bind_measurement"
UNBIND_PROTECTION_MEASUREMENT = "protection.unbind_measurement"
CREATE_PROTECTION_MEASUREMENT_BINDING = "protection.create_measurement_binding"
REBIND_PROTECTION_MEASUREMENT_BINDING = "protection.rebind_measurement_binding"
COMMISSION_PROTECTION_MEASUREMENT_BINDING = "protection.commission_measurement_binding"
SET_SYNCHRONISM_CHECK_CONFIGURATION = "protection.set_synchronism_check_configuration"
CREATE_DIFFERENTIAL_SCHEME = "protection.create_differential_scheme"
UPDATE_DIFFERENTIAL_SCHEME = "protection.update_differential_scheme"
DELETE_DIFFERENTIAL_SCHEME = "protection.delete_differential_scheme"
CREATE_PROTECTION_ZONE = "protection.create_zone"
UPDATE_PROTECTION_ZONE = "protection.update_zone"
DELETE_PROTECTION_ZONE = "protection.delete_zone"


def _command(command_type: str, payload: dict[str, Any], *, command_id: UUID | None = None,
             correlation_id: UUID | None = None, causation_id: UUID | None = None) -> dict[str, Any]:
    return {"command_type": command_type, "payload": payload, "command_id": command_id or uuid4(),
            "correlation_id": correlation_id, "causation_id": causation_id}


class CreateProtectionConfigurationCommand(Command):
    def __init__(self, *, configuration: ProtectionFunctionConfiguration,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(configuration, ProtectionFunctionConfiguration):
            raise TypeError("configuration must be ProtectionFunctionConfiguration.")
        super().__init__(**_command(CREATE_PROTECTION_CONFIGURATION, {"configuration": configuration},
                                   command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))


class UpdateProtectionConfigurationCommand(Command):
    def __init__(self, *, configuration: ProtectionFunctionConfiguration,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(configuration, ProtectionFunctionConfiguration):
            raise TypeError("configuration must be ProtectionFunctionConfiguration.")
        super().__init__(**_command(UPDATE_PROTECTION_CONFIGURATION, {"configuration": configuration},
                                   command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))


class CommissionProtectionMeasurementBindingCommand(Command):
    """Persist one explicitly validated CT/PT/CVT commissioning record."""

    def __init__(self, *, binding_id: str, commissioning: ProtectionInstrumentCommissioning,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(binding_id, str) or not binding_id.strip():
            raise ValueError("binding_id must be a non-empty string.")
        if not isinstance(commissioning, ProtectionInstrumentCommissioning):
            raise TypeError("commissioning must be ProtectionInstrumentCommissioning.")
        super().__init__(**_command(
            COMMISSION_PROTECTION_MEASUREMENT_BINDING,
            {"binding_id": binding_id.strip(), "commissioning": commissioning},
            command_id=command_id, correlation_id=correlation_id, causation_id=causation_id,
        ))


class BindProtectionMeasurementCommand(Command):
    """Bind one canonical MeasurementChannel to one configured relay input."""

    def __init__(self, *, element_id: str, input_name: str, channel_id: str,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        for name, value in (("element_id", element_id), ("input_name", input_name), ("channel_id", channel_id)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        super().__init__(**_command(
            BIND_PROTECTION_MEASUREMENT,
            {"element_id": element_id.strip(), "input_name": input_name.strip(), "channel_id": channel_id.strip()},
            command_id=command_id, correlation_id=correlation_id, causation_id=causation_id,
        ))


class UnbindProtectionMeasurementCommand(Command):
    """Remove one relay-input MeasurementChannel binding."""

    def __init__(self, *, element_id: str, input_name: str,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        for name, value in (("element_id", element_id), ("input_name", input_name)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        super().__init__(**_command(
            UNBIND_PROTECTION_MEASUREMENT,
            {"element_id": element_id.strip(), "input_name": input_name.strip()},
            command_id=command_id, correlation_id=correlation_id, causation_id=causation_id,
        ))

class CreateProtectionMeasurementBindingCommand(Command):
    """Create one canonical source-to-RelayInput measurement binding."""

    def __init__(
        self,
        *,
        binding: ProtectionMeasurementBinding,
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be ProtectionMeasurementBinding.")
        if (
            binding.instrument_primary_side is not None
            or binding.instrument_primary_component_fingerprint is not None
        ):
            raise ValueError("Create command requires an unassociated candidate binding.")
        super().__init__(**_command(
            CREATE_PROTECTION_MEASUREMENT_BINDING,
            {
                "binding": binding,
                "binding_id": binding.binding_id,
                "protection_element_id": binding.protection_element_id,
            },
            command_id=command_id,
            correlation_id=correlation_id,
            causation_id=causation_id,
        ))


class RebindProtectionMeasurementBindingCommand(Command):
    """Explicitly re-resolve one persisted CT primary-side association."""

    def __init__(
        self,
        *,
        binding: ProtectionMeasurementBinding,
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be ProtectionMeasurementBinding.")
        if (
            binding.instrument_primary_side is not None
            or binding.instrument_primary_component_fingerprint is not None
        ):
            raise ValueError("Rebind command requires an unassociated candidate binding.")
        super().__init__(**_command(
            REBIND_PROTECTION_MEASUREMENT_BINDING,
            {
                "binding": binding,
                "binding_id": binding.binding_id,
                "protection_element_id": binding.protection_element_id,
            },
            command_id=command_id,
            correlation_id=correlation_id,
            causation_id=causation_id,
        ))


class DeleteProtectionConfigurationCommand(Command):
    def __init__(self, *, element_id: str,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(element_id, str) or not element_id.strip():
            raise ValueError("element_id must be a non-empty string.")
        super().__init__(**_command(DELETE_PROTECTION_CONFIGURATION, {"element_id": element_id.strip()},
                                   command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))



class CreateProtectionZoneCommand(Command):
    """Create one project-owned Protection zone from explicit canonical identities."""

    def __init__(self, *, zone: ProtectionZoneConfiguration,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(zone, ProtectionZoneConfiguration):
            raise TypeError("zone must be ProtectionZoneConfiguration.")
        super().__init__(**_command(
            CREATE_PROTECTION_ZONE,
            {"zone": zone, "zone_id": zone.zone_id, "project_id": zone.project_id},
            command_id=command_id, correlation_id=correlation_id, causation_id=causation_id,
        ))


class UpdateProtectionZoneCommand(Command):
    """Replace one Protection zone while retaining its stable zone identity."""

    def __init__(self, *, zone: ProtectionZoneConfiguration,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(zone, ProtectionZoneConfiguration):
            raise TypeError("zone must be ProtectionZoneConfiguration.")
        super().__init__(**_command(
            UPDATE_PROTECTION_ZONE,
            {"zone": zone, "zone_id": zone.zone_id, "project_id": zone.project_id},
            command_id=command_id, correlation_id=correlation_id, causation_id=causation_id,
        ))


class DeleteProtectionZoneCommand(Command):
    """Delete one Protection zone by its canonical project-owned identity."""

    def __init__(self, *, zone_id: str,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(zone_id, str) or not zone_id.strip():
            raise ValueError("zone_id must be a non-empty string.")
        super().__init__(**_command(
            DELETE_PROTECTION_ZONE,
            {"zone_id": zone_id.strip()},
            command_id=command_id, correlation_id=correlation_id, causation_id=causation_id,
        ))


class CreateDifferentialSchemeCommand(Command):
    def __init__(self, *, scheme: DifferentialProtectionSchemeConfiguration,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
            raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
        super().__init__(**_command(CREATE_DIFFERENTIAL_SCHEME, {
            "scheme": scheme, "protection_element_id": scheme.protection_element_id,
        },
                                   command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))


class UpdateDifferentialSchemeCommand(Command):
    def __init__(self, *, scheme: DifferentialProtectionSchemeConfiguration,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
            raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
        super().__init__(**_command(UPDATE_DIFFERENTIAL_SCHEME, {
            "scheme": scheme, "protection_element_id": scheme.protection_element_id,
        },
                                   command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))


class DeleteDifferentialSchemeCommand(Command):
    def __init__(self, *, scheme_id: str,
                 command_id: UUID | None = None, correlation_id: UUID | None = None,
                 causation_id: UUID | None = None) -> None:
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        super().__init__(**_command(DELETE_DIFFERENTIAL_SCHEME, {"scheme_id": scheme_id.strip()},
                                   command_id=command_id, correlation_id=correlation_id, causation_id=causation_id))


class SetSynchronismCheckConfigurationCommand(Command):
    """Replace or disable the active project's typed ANSI 25 breaker-policy registry."""

    def __init__(
        self,
        *,
        configuration: Mapping[str, Any] | None,
        command_id: UUID | None = None,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
    ) -> None:
        if configuration is not None and not isinstance(configuration, Mapping):
            raise TypeError("configuration must be a mapping or None.")
        payload = None if configuration is None else dict(configuration)
        super().__init__(**_command(
            SET_SYNCHRONISM_CHECK_CONFIGURATION,
            {"configuration": payload},
            command_id=command_id,
            correlation_id=correlation_id,
            causation_id=causation_id,
        ))


# Transformer ANSI 87T commissioning and winding-to-CT association lifecycle.
APPROVE_TRANSFORMER_87T_COMMISSIONING = "protection.approve_transformer_87t_commissioning"
REVOKE_TRANSFORMER_87T_COMMISSIONING = "protection.revoke_transformer_87t_commissioning"
RECORD_TRANSFORMER_87T_ASSOCIATIONS = "protection.record_transformer_87t_associations"
INVALIDATE_TRANSFORMER_87T_ASSOCIATIONS = "protection.invalidate_transformer_87t_associations"


__all__ = [
    "APPROVE_TRANSFORMER_87T_COMMISSIONING", "REVOKE_TRANSFORMER_87T_COMMISSIONING",
    "RECORD_TRANSFORMER_87T_ASSOCIATIONS", "INVALIDATE_TRANSFORMER_87T_ASSOCIATIONS",
    "CREATE_PROTECTION_CONFIGURATION", "UPDATE_PROTECTION_CONFIGURATION", "DELETE_PROTECTION_CONFIGURATION", "BIND_PROTECTION_MEASUREMENT", "UNBIND_PROTECTION_MEASUREMENT", "SET_SYNCHRONISM_CHECK_CONFIGURATION",
    "CREATE_DIFFERENTIAL_SCHEME", "UPDATE_DIFFERENTIAL_SCHEME", "DELETE_DIFFERENTIAL_SCHEME",
    "CREATE_PROTECTION_ZONE", "UPDATE_PROTECTION_ZONE", "DELETE_PROTECTION_ZONE",
    "CreateProtectionZoneCommand", "UpdateProtectionZoneCommand", "DeleteProtectionZoneCommand",
    "CREATE_PROTECTION_MEASUREMENT_BINDING", "CreateProtectionMeasurementBindingCommand",
    "COMMISSION_PROTECTION_MEASUREMENT_BINDING", "CommissionProtectionMeasurementBindingCommand",
    "REBIND_PROTECTION_MEASUREMENT_BINDING", "RebindProtectionMeasurementBindingCommand",
    "CreateDifferentialSchemeCommand", "UpdateDifferentialSchemeCommand", "DeleteDifferentialSchemeCommand",
    "CreateProtectionConfigurationCommand", "UpdateProtectionConfigurationCommand",
    "DeleteProtectionConfigurationCommand", "BindProtectionMeasurementCommand", "UnbindProtectionMeasurementCommand",
    "SetSynchronismCheckConfigurationCommand",
]
