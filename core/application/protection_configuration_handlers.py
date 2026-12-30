# Author: Subhendu Mishra
"""Application command handlers for project-scoped protection configuration."""

from __future__ import annotations

from typing import Mapping

from .results import ApplicationResult

from .commands.measurement_commands import CREATE_MEASUREMENT_CHANNEL, CREATE_TEMPERATURE_MEASUREMENT_CHANNEL, UPDATE_MEASUREMENT_CHANNEL, DELETE_MEASUREMENT_CHANNEL

from .commands.protection_configuration_commands import (
    CREATE_PROTECTION_CONFIGURATION,
    UPDATE_PROTECTION_CONFIGURATION,
    DELETE_PROTECTION_CONFIGURATION,
    BIND_PROTECTION_MEASUREMENT,
    UNBIND_PROTECTION_MEASUREMENT,
    CREATE_PROTECTION_MEASUREMENT_BINDING,
    REBIND_PROTECTION_MEASUREMENT_BINDING,
    COMMISSION_PROTECTION_MEASUREMENT_BINDING,
    SET_SYNCHRONISM_CHECK_CONFIGURATION,
    CREATE_DIFFERENTIAL_SCHEME,
    UPDATE_DIFFERENTIAL_SCHEME,
    DELETE_DIFFERENTIAL_SCHEME,
    CREATE_PROTECTION_ZONE,
    UPDATE_PROTECTION_ZONE,
    DELETE_PROTECTION_ZONE,
    APPROVE_TRANSFORMER_87T_COMMISSIONING,
    REVOKE_TRANSFORMER_87T_COMMISSIONING,
    RECORD_TRANSFORMER_87T_ASSOCIATIONS,
    INVALIDATE_TRANSFORMER_87T_ASSOCIATIONS,
)


class ProtectionConfigurationHandlers:
    """Bind protection configuration commands to the canonical Application service."""

    def __init__(self, service) -> None:
        if service is None:
            raise ValueError("service is required.")
        self._service = service

    def handlers(self) -> Mapping[str, object]:
        return {
            CREATE_PROTECTION_CONFIGURATION: self.create_configuration,
            UPDATE_PROTECTION_CONFIGURATION: self.update_configuration,
            DELETE_PROTECTION_CONFIGURATION: self.delete_configuration,
            BIND_PROTECTION_MEASUREMENT: self.bind_measurement,
            UNBIND_PROTECTION_MEASUREMENT: self.unbind_measurement,
            CREATE_PROTECTION_MEASUREMENT_BINDING: self.create_measurement_binding,
            REBIND_PROTECTION_MEASUREMENT_BINDING: self.rebind_measurement_binding,
            COMMISSION_PROTECTION_MEASUREMENT_BINDING: self.commission_measurement_binding,
            SET_SYNCHRONISM_CHECK_CONFIGURATION: self.set_synchronism_check_configuration,
            CREATE_DIFFERENTIAL_SCHEME: self.create_differential_scheme,
            UPDATE_DIFFERENTIAL_SCHEME: self.update_differential_scheme,
            DELETE_DIFFERENTIAL_SCHEME: self.delete_differential_scheme,
            CREATE_PROTECTION_ZONE: self.create_protection_zone,
            UPDATE_PROTECTION_ZONE: self.update_protection_zone,
            DELETE_PROTECTION_ZONE: self.delete_protection_zone,
        }

    def create_configuration(self, command, context, transaction):
        return self._service.create_configuration(transaction=transaction, **command.payload)

    def update_configuration(self, command, context, transaction):
        return self._service.update_configuration(transaction=transaction, **command.payload)

    def delete_configuration(self, command, context, transaction):
        return self._service.delete_configuration(transaction=transaction, **command.payload)

    def commission_measurement_binding(self, command, context, transaction):
        return self._service.commission_measurement_binding(transaction=transaction, **command.payload)

    def bind_measurement(self, command, context, transaction):
        return self._service.bind_measurement(transaction=transaction, **command.payload)

    def unbind_measurement(self, command, context, transaction):
        return self._service.unbind_measurement(transaction=transaction, **command.payload)

    def create_measurement_binding(self, command, context, transaction):
        binding = command.payload["binding"]
        if (
            command.payload["binding_id"] != binding.binding_id
            or command.payload["protection_element_id"] != binding.protection_element_id
        ):
            raise ValueError("Create binding command identity metadata does not match its immutable binding.")
        return self._service.create_measurement_binding(transaction=transaction, binding=binding)

    def rebind_measurement_binding(self, command, context, transaction):
        binding = command.payload["binding"]
        if (
            command.payload["binding_id"] != binding.binding_id
            or command.payload["protection_element_id"] != binding.protection_element_id
        ):
            raise ValueError("Rebind command identity metadata does not match its immutable binding.")
        return self._service.rebind_measurement_binding(transaction=transaction, binding=binding)

    def set_synchronism_check_configuration(self, command, context, transaction):
        return self._service.set_synchronism_check_configuration(transaction=transaction, **command.payload)

    @staticmethod
    def _differential_scheme_from_command(command):
        scheme = command.payload["scheme"]
        owner_id = command.payload["protection_element_id"]
        if owner_id != scheme.protection_element_id:
            raise ValueError("Differential command owner metadata does not match its immutable scheme.")
        return scheme

    def create_differential_scheme(self, command, context, transaction):
        scheme = self._differential_scheme_from_command(command)
        return self._service.create_differential_scheme(transaction=transaction, scheme=scheme)

    def update_differential_scheme(self, command, context, transaction):
        scheme = self._differential_scheme_from_command(command)
        return self._service.update_differential_scheme(transaction=transaction, scheme=scheme)

    def delete_differential_scheme(self, command, context, transaction):
        return self._service.delete_differential_scheme(transaction=transaction, **command.payload)

    @staticmethod
    def _zone_from_command(command):
        zone = command.payload["zone"]
        if (
            command.payload.get("zone_id") != zone.zone_id
            or command.payload.get("project_id") != zone.project_id
        ):
            raise ValueError("Protection zone command identity metadata does not match its immutable zone.")
        return zone

    def create_protection_zone(self, command, context, transaction):
        return self._service.create_protection_zone(
            transaction=transaction, zone=self._zone_from_command(command)
        )

    def update_protection_zone(self, command, context, transaction):
        return self._service.update_protection_zone(
            transaction=transaction, zone=self._zone_from_command(command)
        )

    def delete_protection_zone(self, command, context, transaction):
        return self._service.delete_protection_zone(
            transaction=transaction, **command.payload
        )

class TransformerDifferentialCommissioningHandlers:
    """Bind provider-authorized 87T commissioning commands to its Application service."""

    def __init__(self, service) -> None:
        if service is None:
            raise ValueError("transformer differential commissioning service is required.")
        self._service = service

    def handlers(self) -> Mapping[str, object]:
        return {
            APPROVE_TRANSFORMER_87T_COMMISSIONING: self.approve,
            REVOKE_TRANSFORMER_87T_COMMISSIONING: self.revoke,
        }

    def approve(self, command, context, transaction):
        snapshot = command.payload.get("snapshot")
        if snapshot is None:
            raise ValueError("87T commissioning approval command requires an exact live evidence snapshot.")
        return self._service.approve(
            snapshot=snapshot,
            record_id=command.payload.get("record_id"),
            transaction=transaction,
        )

    def revoke(self, command, context, transaction):
        snapshot = command.payload.get("snapshot")
        reason = command.payload.get("reason")
        if snapshot is None or not isinstance(reason, str) or not reason.strip():
            raise ValueError("87T commissioning revocation requires an exact snapshot and explicit reason.")
        return self._service.revoke(
            snapshot=snapshot,
            reason=reason,
            record_id=command.payload.get("record_id"),
            transaction=transaction,
        )


class TransformerDifferentialAssociationLifecycleHandlers:
    """Route explicit 87T association lifecycle changes through Application transactions."""

    def __init__(self, service) -> None:
        if service is None:
            raise ValueError("transformer differential association lifecycle service is required.")
        self._service = service

    def handlers(self) -> Mapping[str, object]:
        return {
            RECORD_TRANSFORMER_87T_ASSOCIATIONS: self.record,
            INVALIDATE_TRANSFORMER_87T_ASSOCIATIONS: self.invalidate,
        }

    def record(self, command, context, transaction):
        scheme_id = command.payload.get("scheme_id")
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("87T association record command requires scheme_id.")
        records = self._service.record_current_associations(
            scheme_id=scheme_id, transaction=transaction
        )
        return ApplicationResult.success_result(
            value=records,
            message=f"Transformer 87T association lifecycle recorded: {scheme_id}",
            metadata={"scheme_id": scheme_id, "record_count": len(records), "readiness_only": True},
        )

    def invalidate(self, command, context, transaction):
        scheme_id = command.payload.get("scheme_id")
        reason = command.payload.get("reason")
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("87T association invalidation command requires scheme_id.")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("87T association invalidation command requires an explicit reason.")
        records = self._service.invalidate_associations(
            scheme_id=scheme_id, reason=reason, transaction=transaction
        )
        return ApplicationResult.success_result(
            value=records,
            message=f"Transformer 87T association lifecycle invalidated: {scheme_id}",
            metadata={"scheme_id": scheme_id, "record_count": len(records), "readiness_only": True},
        )


class MeasurementChannelCommandHandlers:
    """Route explicit measurement authoring through the canonical Application services."""

    def __init__(self, service, *, acquisition_profile_registry=None, network_provider=None) -> None:
        if service is None:
            raise ValueError("measurement channel service is required.")
        if acquisition_profile_registry is not None and not callable(getattr(acquisition_profile_registry, "upsert_profile", None)):
            raise TypeError("acquisition_profile_registry must expose upsert_profile().")
        if network_provider is not None and not callable(network_provider):
            raise TypeError("network_provider must be callable.")
        self._service = service
        self._acquisition_profile_registry = acquisition_profile_registry
        self._network_provider = network_provider

    def handlers(self) -> Mapping[str, object]:
        return {
            CREATE_MEASUREMENT_CHANNEL: self.create_channel,
            CREATE_TEMPERATURE_MEASUREMENT_CHANNEL: self.create_temperature_channel,
            UPDATE_MEASUREMENT_CHANNEL: self.update_channel,
            DELETE_MEASUREMENT_CHANNEL: self.delete_channel,
        }

    def create_temperature_channel(self, command, context, transaction):
        registry = self._acquisition_profile_registry
        network_provider = self._network_provider
        if registry is None or network_provider is None:
            raise RuntimeError("RTD/Thermocouple authoring requires the active acquisition profile registry and Network provider.")
        previous_registry_state = registry.snapshot_state()
        result = self._service.create_temperature_channel(
            transaction=transaction, definition=command.payload["definition"]
        )
        # The command transaction owns both channel and profile state. If profile
        # validation fails, the channel creation and registry change roll back
        # together; no half-configured sensor channel is committed.
        transaction.record_undo(
            lambda state=previous_registry_state: registry.restore_state(state)
        )
        registry.upsert_profile(
            command.payload["acquisition_profile"],
            network=network_provider(),
            channels=self._service.channels,
        )
        return result

    def create_channel(self, command, context, transaction):
        return self._service.create_channel(
            transaction=transaction, **command.payload
        )

    def update_channel(self, command, context, transaction):
        return self._service.update_channel(
            transaction=transaction, **command.payload
        )

    def delete_channel(self, command, context, transaction):
        return self._service.delete_channel(
            transaction=transaction, **command.payload
        )


__all__ = ["ProtectionConfigurationHandlers", "MeasurementChannelCommandHandlers", "TransformerDifferentialCommissioningHandlers", "TransformerDifferentialAssociationLifecycleHandlers"]
