# ============================================================
# File: core/application/services/protection_configuration_service.py
# GridForge V2 — Protection Configuration Service
# Author: Subhendu Mishra
# ============================================================

"""Application service for project-scoped protection configuration."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from hashlib import sha256
import json
from math import isfinite
from typing import Any

from core.application.errors import DomainError, ResourceError
from core.application.results import ApplicationResult
from core.application.transaction import Transaction
from core.model import Branch, Bus, CurrentTransformer, CVT, PT, EndpointReference, EquipmentType
from core.model.endpoint_reference import is_canonical_bus_attachment_id
from core.network.connectivity import ConnectivityResolver
from core.network.topology_endpoint_reference import TopologyEndpointReference
from core.network.network import Network
from core.measurement.measurement_channel import MeasurementChannel, MeasurementPhase, MeasurementQuality, MeasurementSignalType
from core.protection.factory import ProtectionFactory
from core.protection.earth_fault_64 import ANSI64Settings, ANSI64REFSettings
from core.protection.differential import (
    DifferentialCurrentSample,
    DifferentialProtectionEvaluationReport,
    evaluate_differential_scheme,
)
from core.protection.function_catalog import ProtectionFunctionStatus, get_protection_function
from core.protection.input_contracts import validate_protection_input_contracts
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding
from core.application.synchronism_check import SynchronismCheckProjectConfiguration
from core.protection.project_configuration import (
    ProtectionFunctionConfiguration,
    DifferentialProtectionSchemeConfiguration,
    ProtectionZoneConfiguration,
    ProtectionZoneDirectionalOperatingEvidence,
    ProtectionProjectConfiguration,
)


class ProtectionConfigurationService:
    """Own mutable project association state without owning physical equipment."""

    def __init__(self, configuration: ProtectionProjectConfiguration, network_provider: Callable[[], Network | None] | None = None, measurement_channel_provider: Callable[[], Mapping[str, MeasurementChannel]] | None = None, protection_study_result_provider: Callable[[str], Any] | None = None) -> None:
        self._configuration: ProtectionProjectConfiguration | None = None
        if network_provider is not None and not callable(network_provider): raise TypeError("network_provider must be callable.")
        if measurement_channel_provider is not None and not callable(measurement_channel_provider): raise TypeError("measurement_channel_provider must be callable.")
        if protection_study_result_provider is not None and not callable(protection_study_result_provider): raise TypeError("protection_study_result_provider must be callable.")
        self._network_provider = network_provider
        self._measurement_channel_provider = measurement_channel_provider
        self._protection_study_result_provider = protection_study_result_provider
        self.activate(configuration)

    @property
    def configuration(self) -> ProtectionProjectConfiguration | None: return self._configuration
    def activate(self, configuration: ProtectionProjectConfiguration) -> None:
        if not isinstance(configuration, ProtectionProjectConfiguration): raise TypeError("configuration must be ProtectionProjectConfiguration.")
        self._configuration = configuration
    def references_measurement_channel(self, channel_id: str) -> bool:
        """Return whether Protection input or ANSI 25 policy still consumes a channel."""
        if not isinstance(channel_id, str) or not channel_id.strip():
            raise ValueError("channel_id must be a non-empty string.")
        active = self._configuration
        if active is None:
            return False
        target = channel_id.strip()
        for element in active.elements:
            configured = getattr(element, "input_channel_ids", {})
            if target in configured.values():
                return True
        synchronism = getattr(active, "synchronism_check_configuration", None)
        if isinstance(synchronism, Mapping):
            breakers = synchronism.get("breakers", {})
        else:
            breakers = getattr(synchronism, "breakers", {}) if synchronism is not None else {}
        for policy in getattr(breakers, "values", lambda: ())():
            if isinstance(policy, Mapping):
                channel_ids = policy.get("measurement_channel_ids", {})
            else:
                channel_ids = getattr(policy, "measurement_channel_ids", {})
            if target in getattr(channel_ids, "values", lambda: ())():
                return True
        return False

    def deactivate(self) -> None: self._configuration = None
    def _require_configuration(self) -> ProtectionProjectConfiguration:
        if self._configuration is None: raise RuntimeError("No active project protection configuration.")
        return self._configuration

    @staticmethod
    def _ct_primary_component_fingerprint(component) -> str:
        """Hash canonical topology endpoint identities, independent of graph iteration order."""
        identities = []
        for reference in component:
            if reference.is_terminal:
                endpoint = reference.terminal_reference
                identities.append((
                    "terminal",
                    endpoint.equipment_type.value,
                    endpoint.object_id,
                    endpoint.terminal_role,
                ))
            elif reference.is_bus:
                endpoint = reference.bus_reference
                identities.append((
                    "bus",
                    endpoint.object_id,
                    endpoint.attachment_id,
                ))
            elif reference.is_junction:
                identities.append(("junction", reference.junction_id))
            else:
                raise DomainError(
                    code="PROTECTION_CT_PRIMARY_TOPOLOGY_INVALID",
                    message="CT primary component contains an unsupported topology endpoint kind.",
                    details={"endpoint_kind": str(reference.kind)},
                )
        canonical = sorted(identities)
        payload = json.dumps(canonical, ensure_ascii=True, separators=(",", ":"))
        return "ct-primary-component:v1:" + sha256(payload.encode("ascii")).hexdigest()

    def validate_measurement_binding_associations(
        self,
        network: Network | None = None,
    ) -> tuple[str, ...]:
        """Revalidate persisted CT P1/P2 association identities against live topology."""
        active = self._require_configuration()
        active_network = network
        if active_network is None and self._network_provider is not None:
            active_network = self._network_provider()
        if active_network is None:
            return ("active Network is unavailable; CT primary-side association cannot be established.",)

        diagnostics: list[str] = []
        resolver = ConnectivityResolver(active_network)
        for binding in active.measurement_bindings:
            prefix = f"binding={binding.binding_id!r}, element={binding.protection_element_id!r}"
            raw_commissioning = binding.metadata.get("instrument_commissioning")
            if raw_commissioning is None:
                diagnostics.append(
                    f"{prefix}: commissioning evidence is missing; instrument-backed Protection measurements "
                    "cannot be treated as validated engineering inputs."
                )
            else:
                try:
                    from core.protection.instrument_commissioning import ProtectionInstrumentCommissioning
                    commissioning = ProtectionInstrumentCommissioning.from_dict(raw_commissioning)
                    channels = self._measurement_channel_provider() if self._measurement_channel_provider is not None else None
                    if channels is None or binding.channel_id not in channels:
                        diagnostics.append(f"{prefix}: commissioned MeasurementChannel is unavailable for provenance revalidation.")
                    else:
                        diagnostics.extend(
                            f"{prefix}: {item}" for item in commissioning.validate_binding(
                                binding, channels[binding.channel_id]
                            )
                        )
                except (TypeError, ValueError, KeyError) as exc:
                    diagnostics.append(f"{prefix}: persisted commissioning evidence is invalid: {exc}.")
            if binding.measurement_type.strip().lower() != "current":
                continue
            prefix = f"binding={binding.binding_id!r}, element={binding.protection_element_id!r}"
            if (
                binding.instrument_primary_side is None
                or binding.instrument_primary_component_fingerprint is None
            ):
                diagnostics.append(
                    f"{prefix}: legacy CT binding has no persisted P1/P2 component identity; explicit rebind is required."
                )
                continue
            try:
                instrument = active_network.get_by_identity(binding.instrument_id)
                if not isinstance(instrument, CurrentTransformer):
                    raise ValueError("bound instrument is not an authoritative CurrentTransformer")
                source_reference = binding.source_endpoint_reference
                if source_reference.is_bus:
                    selected_endpoint = TopologyEndpointReference.from_bus(source_reference)
                elif source_reference.is_terminal:
                    selected_endpoint = TopologyEndpointReference.from_terminal(source_reference)
                else:
                    raise ValueError("source endpoint is neither a terminal nor a Bus attachment")
                primary_references = {
                    role: EndpointReference.terminal(
                        equipment_type=EquipmentType("ct"),
                        equipment_id=instrument.id,
                        terminal_role=role,
                    )
                    for role in ("P1", "P2")
                }
                components = {
                    role: resolver.topology_component(
                        TopologyEndpointReference.from_terminal(reference)
                    )
                    for role, reference in primary_references.items()
                }
                if set(components["P1"]) == set(components["P2"]):
                    raise ValueError("CT P1 and P2 resolve to the same topology component")
                matching_roles = tuple(
                    role for role, component in components.items()
                    if selected_endpoint in component
                )
                if len(matching_roles) != 1:
                    raise ValueError(
                        f"selected source endpoint belongs to {len(matching_roles)} CT primary components"
                    )
                resolved_side = matching_roles[0]
                resolved_fingerprint = self._ct_primary_component_fingerprint(
                    components[resolved_side]
                )
                if binding.instrument_primary_side != resolved_side:
                    diagnostics.append(
                        f"{prefix}: persisted CT primary side {binding.instrument_primary_side!r} "
                        f"does not match resolved side {resolved_side!r}; explicit rebind is required."
                    )
                    continue
                if binding.instrument_primary_component_fingerprint != resolved_fingerprint:
                    diagnostics.append(
                        f"{prefix}: CT primary component membership changed; explicit rebind is required."
                    )
            except (TypeError, ValueError, KeyError, AttributeError) as exc:
                diagnostics.append(f"{prefix}: CT primary association cannot be resolved safely: {exc}.")
        return tuple(diagnostics)

    @staticmethod
    def _validate_differential_scheme_ownership(
        active: ProtectionProjectConfiguration,
        scheme: DifferentialProtectionSchemeConfiguration,
    ) -> None:
        """Validate scheme ownership independently at the Application boundary."""
        try:
            active.get(scheme.protection_element_id)
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_DIFFERENTIAL_OWNER_NOT_FOUND",
                message="Differential scheme Protection element owner is not configured.",
                details={"scheme_id": scheme.scheme_id, "protection_element_id": scheme.protection_element_id},
            ) from exc

        for binding_id in scheme.measurement_binding_ids:
            try:
                binding = active.get_measurement_binding(binding_id)
            except KeyError as exc:
                raise ResourceError(
                    code="PROTECTION_DIFFERENTIAL_BINDING_NOT_FOUND",
                    message="Differential scheme references a missing measurement binding.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id},
                ) from exc
            if binding.protection_element_id != scheme.protection_element_id:
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_OWNER_MISMATCH",
                    message="Every differential member binding must belong to the scheme's explicit Protection element owner.",
                    details={
                        "scheme_id": scheme.scheme_id,
                        "protection_element_id": scheme.protection_element_id,
                        "binding_id": binding_id,
                        "binding_owner_id": binding.protection_element_id,
                    },
                )
            if binding.measurement_type.strip().lower() != "current":
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_MEMBER_NOT_CURRENT",
                    message="Differential scheme members must be current measurement bindings.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id},
                )

    def validate_configuration(
        self,
        configuration: ProtectionFunctionConfiguration,
        *,
        network: Network | None = None,
        channels: Mapping[str, MeasurementChannel] | None = None,
    ) -> None:
        """Validate against active state or explicit candidate activation authorities.

        Candidate project activation runs before ProjectLifecycleService publishes
        its new network pointer. Supplying the candidate authorities prevents
        validation from accidentally consulting the previous project's providers.
        """
        self._validate_configuration(configuration, network=network, channels=channels)

    def _validate_configuration(
        self,
        configuration: ProtectionFunctionConfiguration,
        *,
        network: Network | None = None,
        channels: Mapping[str, MeasurementChannel] | None = None,
    ) -> None:
        if not isinstance(configuration.settings, Mapping): raise TypeError("Protection configuration settings must be a mapping.")
        spec = get_protection_function(configuration.function_code)
        code = str(configuration.function_code).strip().upper()
        if code in {"64", "64REF"}:
            if configuration.enabled:
                raise DomainError(
                    code="PROTECTION_PARTIAL_FUNCTION_NOT_ACTIVATION_READY",
                    message=f"ANSI {code} is a partial foundation and cannot be enabled for protection execution.",
                    details={"element_id": configuration.element_id, "function_code": code},
                )
            try:
                if code == "64":
                    ANSI64Settings(**dict(configuration.settings))
                    if configuration.residual_current_input is None:
                        raise ValueError("ANSI 64 requires an explicit residual_current_input source contract.")
                else:
                    ANSI64REFSettings(**dict(configuration.settings))
                    if configuration.residual_current_input is not None:
                        raise ValueError("ANSI 64REF requires separate phase-residual and neutral-current channels, not a derived residual source.")
            except (TypeError, ValueError) as exc:
                raise DomainError(
                    code="PROTECTION_PARTIAL_FUNCTION_CONFIGURATION_INVALID",
                    message=f"ANSI {code} configuration is invalid.",
                    details={"element_id": configuration.element_id, "diagnostic": str(exc)},
                ) from exc
        else:
            if spec.status is not ProtectionFunctionStatus.IMPLEMENTED or spec.implementation is None:
                raise DomainError(code="PROTECTION_FUNCTION_NOT_IMPLEMENTED", message=f"Protection function is not implemented: {configuration.function_code}", details={"function_code": configuration.function_code})
            ProtectionFactory._build_settings(spec.implementation, configuration.settings)
        for name, channel_id in configuration.input_channel_ids.items():
            if not isinstance(name, str) or not name.strip() or not isinstance(channel_id, str) or not channel_id.strip(): raise ValueError("Protection input channel names and IDs must be non-empty strings.")
        active_channels = channels
        if active_channels is None and self._measurement_channel_provider is not None:
            active_channels = self._measurement_channel_provider()
        if str(configuration.function_code).strip().upper() == "64REF" and active_channels is None:
            raise DomainError(
                code="PROTECTION_64REF_CHANNEL_REGISTRY_UNAVAILABLE",
                message="ANSI 64REF configuration requires the authoritative MeasurementChannel registry.",
                details={"element_id": configuration.element_id},
            )
        if str(configuration.function_code).strip().upper() in {"24", "32"} and active_channels is None:
            raise DomainError(
                code="PROTECTION_GENERATOR_MEASUREMENT_REGISTRY_UNAVAILABLE",
                message="ANSI 24/32 configuration requires the authoritative MeasurementChannel registry.",
                details={"element_id": configuration.element_id, "function_code": configuration.function_code},
            )
        if active_channels is not None:
            for name, channel_id in configuration.input_channel_ids.items():
                if channel_id not in active_channels:
                    raise ResourceError(code="PROTECTION_CHANNEL_NOT_FOUND", message=f"Measurement channel not found for protection input {name}: {channel_id}", details={"channel_id": channel_id, "element_id": configuration.element_id, "input_name": name})
                if not isinstance(active_channels[channel_id], MeasurementChannel):
                    raise TypeError(f"Measurement channel provider returned an invalid channel for {channel_id}.")
            contract_diagnostics = validate_protection_input_contracts(
                configuration, active_channels, require_all_bindings=False
            )
            if contract_diagnostics:
                raise DomainError(
                    code="PROTECTION_INPUT_CONTRACT_INVALID",
                    message="Protection input binding violates its declared measurement contract.",
                    details={"element_id": configuration.element_id, "diagnostics": contract_diagnostics},
                )
            code = str(configuration.function_code).strip().upper()
            if code in {"24", "32"}:
                settings = configuration.settings
                source_specs = (
                    (("voltage", "voltage_instrument_id"), ("frequency", "frequency_source_id"))
                    if code == "24" else (("active_power", "instrument_id"),)
                )
                for input_name, instrument_setting in source_specs:
                    channel_id = configuration.input_channel_ids.get(input_name)
                    if not isinstance(channel_id, str) or channel_id not in active_channels:
                        continue
                    channel = active_channels[channel_id]
                    expected_instrument = settings.get(instrument_setting)
                    if channel.source_id != expected_instrument:
                        raise DomainError(
                            code="PROTECTION_GENERATOR_SOURCE_MISMATCH",
                            message=f"ANSI {code} input {input_name!r} is not sourced by its explicitly configured instrument.",
                            details={"element_id": configuration.element_id, "input_name": input_name,
                                     "channel_id": channel_id, "expected_instrument_id": expected_instrument,
                                     "actual_instrument_id": channel.source_id},
                        )
                    terminal = channel.source_terminal
                    if (terminal is None or terminal.equipment_id != settings.get("generator_id")
                            or terminal.terminal_role != settings.get("terminal_role")
                            or channel.source_terminal_id != settings.get("terminal_id")):
                        raise DomainError(
                            code="PROTECTION_GENERATOR_TERMINAL_MISMATCH",
                            message=f"ANSI {code} input {input_name!r} is not bound to the configured generator terminal.",
                            details={"element_id": configuration.element_id, "input_name": input_name,
                                     "channel_id": channel_id, "expected_generator_id": settings.get("generator_id"),
                                     "expected_terminal_id": settings.get("terminal_id"),
                                     "expected_terminal_role": settings.get("terminal_role")},
                        )
                    expected_polarity = (
                        settings.get("voltage_channel_polarity")
                        if code == "24" and input_name == "voltage"
                        else settings.get("expected_channel_polarity") if code == "32" else None
                    )
                    if expected_polarity is not None and channel.polarity != float(expected_polarity):
                        raise DomainError(
                            code="PROTECTION_GENERATOR_POLARITY_MISMATCH",
                            message=f"ANSI {code} input {input_name!r} channel polarity does not match the explicit setting.",
                            details={"element_id": configuration.element_id, "input_name": input_name,
                                     "channel_id": channel_id, "expected_polarity": expected_polarity,
                                     "actual_polarity": channel.polarity},
                        )
        active_network = network
        if active_network is None and self._network_provider is not None:
            active_network = self._network_provider()
        if active_network is not None:
            try:
                active_network.get_by_id("relay", configuration.relay_id)
            except KeyError as exc:
                raise ResourceError(code="PROTECTION_RELAY_NOT_FOUND", message=f"Relay not found for protection configuration: {configuration.relay_id}", details={"relay_id": configuration.relay_id, "element_id": configuration.element_id}) from exc
            if configuration.action_target_type is not None:
                try:
                    target = active_network.get_by_id(
                        configuration.action_target_type,
                        configuration.action_target_id,
                    )
                except (KeyError, ValueError) as exc:
                    raise ResourceError(
                        code="PROTECTION_ACTION_TARGET_NOT_FOUND",
                        message=(
                            "Protection action target not found: "
                            f"{configuration.action_target_type}:{configuration.action_target_id}"
                        ),
                        details={
                            "element_id": configuration.element_id,
                            "target_type": configuration.action_target_type,
                            "target_id": configuration.action_target_id,
                        },
                    ) from exc
                if target is None:
                    raise ResourceError(
                        code="PROTECTION_ACTION_TARGET_NOT_FOUND",
                        message=(
                            "Protection action target not found: "
                            f"{configuration.action_target_type}:{configuration.action_target_id}"
                        ),
                        details={
                            "element_id": configuration.element_id,
                            "target_type": configuration.action_target_type,
                            "target_id": configuration.action_target_id,
                        },
                    )


    def set_synchronism_check_configuration(
        self,
        *,
        configuration: Mapping[str, Any] | None,
        transaction: Transaction,
    ) -> ApplicationResult[Any]:
        """Set the active project's complete ANSI 25 policy registry transactionally."""
        self._require_transaction(transaction)
        active = self._require_configuration()
        if configuration is None:
            normalized = None
        else:
            registry = SynchronismCheckProjectConfiguration.from_dict(configuration)
            normalized = registry.to_dict()
            network = self._network_provider() if self._network_provider is not None else None
            channels = self._measurement_channel_provider() if self._measurement_channel_provider is not None else None
            if network is None or channels is None:
                raise DomainError(
                    code="ANSI25_CONFIGURATION_CONTEXT_UNAVAILABLE",
                    message="ANSI 25 policy cannot be configured without the active Network and measurement registry.",
                    details={"project_id": active.project_id},
                )
            for breaker_id, policy in registry.breakers.items():
                try:
                    network.get_by_id("breaker", breaker_id)
                except (KeyError, ValueError) as exc:
                    raise ResourceError(
                        code="ANSI25_BREAKER_NOT_FOUND",
                        message=f"ANSI 25 policy references an unknown breaker: {breaker_id}",
                        details={"breaker_id": breaker_id},
                    ) from exc
                missing = sorted(set(policy.measurement_channel_ids.values()) - set(channels))
                if missing:
                    raise ResourceError(
                        code="ANSI25_MEASUREMENT_CHANNEL_NOT_FOUND",
                        message="ANSI 25 policy references unavailable measurement channels.",
                        details={"breaker_id": breaker_id, "channel_ids": missing},
                    )
        previous = active.synchronism_check_configuration
        active.set_synchronism_check_configuration(normalized)
        transaction.record_undo(
            lambda previous=previous: active.set_synchronism_check_configuration(previous)
        )
        return ApplicationResult.success_result(
            value=active.synchronism_check_configuration,
            message="ANSI 25 project policy updated." if normalized is not None else "ANSI 25 project policy disabled.",
            metadata={"object_type": "synchronism_check_configuration", "project_id": active.project_id},
        )

    def create_configuration(self, *, configuration: ProtectionFunctionConfiguration, transaction: Transaction) -> ApplicationResult[ProtectionFunctionConfiguration]:
        self._require_transaction(transaction)
        if not isinstance(configuration, ProtectionFunctionConfiguration): raise TypeError("configuration must be ProtectionFunctionConfiguration.")
        self._validate_configuration(configuration); active = self._require_configuration()
        try: active.get(configuration.element_id)
        except KeyError: pass
        else: raise DomainError(code="PROTECTION_CONFIGURATION_ALREADY_EXISTS", message=f"Protection configuration already exists: {configuration.element_id}", details={"element_id": configuration.element_id})
        active.add(configuration); transaction.record_undo(lambda: active.remove(configuration.element_id)); return self._success(configuration, f"Protection configuration created: {configuration.element_id}")

    def update_configuration(self, *, configuration: ProtectionFunctionConfiguration, transaction: Transaction) -> ApplicationResult[ProtectionFunctionConfiguration]:
        self._require_transaction(transaction)
        if not isinstance(configuration, ProtectionFunctionConfiguration): raise TypeError("configuration must be ProtectionFunctionConfiguration.")
        self._validate_configuration(configuration); active = self._require_configuration()
        try: previous = active.get(configuration.element_id)
        except KeyError as exc: raise ResourceError(code="PROTECTION_CONFIGURATION_NOT_FOUND", message=f"Protection configuration not found: {configuration.element_id}", details={"element_id": configuration.element_id}) from exc
        active.replace(configuration)
        transaction.record_undo(lambda previous=previous: active.replace(previous))
        return self._success(
            configuration,
            f"Protection configuration updated: {configuration.element_id}",
            affected_relay_ids=(previous.relay_id, configuration.relay_id),
        )

    def commission_measurement_binding(
        self, *, binding_id: str, commissioning: Any, transaction: Transaction
    ) -> ApplicationResult[ProtectionMeasurementBinding]:
        """Persist validated CT/PT/CVT commissioning evidence transactionally.

        The binding remains the canonical persistence owner; instrument and
        MeasurementChannel objects remain authoritative in Core/measurement.
        """
        self._require_transaction(transaction)
        from core.protection.instrument_commissioning import ProtectionInstrumentCommissioning
        if not isinstance(commissioning, ProtectionInstrumentCommissioning):
            raise TypeError("commissioning must be ProtectionInstrumentCommissioning.")
        if not commissioning.is_qualified:
            raise DomainError(
                code="PROTECTION_COMMISSIONING_LEGACY_UNQUALIFIED",
                message="Schema-v1 commissioning evidence is legacy-unqualified and cannot authorize protection measurements. Recommission with explicitly confirmed canonical units.",
                details={"binding_id": str(binding_id), "schema_version": commissioning.schema_version},
            )
        active = self._require_configuration()
        try:
            previous = active.get_measurement_binding(str(binding_id).strip())
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_MEASUREMENT_BINDING_NOT_FOUND",
                message=f"Protection measurement binding not found: {binding_id}",
                details={"binding_id": binding_id},
            ) from exc
        channels = self._measurement_channel_provider() if self._measurement_channel_provider is not None else None
        if channels is None:
            raise DomainError(
                code="PROTECTION_COMMISSIONING_CHANNEL_REGISTRY_UNAVAILABLE",
                message="Instrument commissioning requires the authoritative MeasurementChannel registry.",
                details={"binding_id": previous.binding_id},
            )
        channel = channels.get(previous.channel_id)
        if channel is None:
            raise ResourceError(
                code="PROTECTION_CHANNEL_NOT_FOUND",
                message=f"Measurement channel not found: {previous.channel_id}",
                details={"binding_id": previous.binding_id, "channel_id": previous.channel_id},
            )
        network = self._network_provider() if self._network_provider is not None else None
        if network is None:
            raise DomainError(
                code="PROTECTION_COMMISSIONING_NETWORK_UNAVAILABLE",
                message="Instrument commissioning requires the authoritative Core Network.",
                details={"binding_id": previous.binding_id, "instrument_id": commissioning.instrument_id},
            )
        try:
            instrument = network.get_by_identity(commissioning.instrument_id)
        except (KeyError, ValueError) as exc:
            raise ResourceError(
                code="PROTECTION_COMMISSIONING_INSTRUMENT_NOT_FOUND",
                message=f"Commissioned instrument not found: {commissioning.instrument_id}",
                details={"binding_id": previous.binding_id, "instrument_id": commissioning.instrument_id},
            ) from exc
        expected_type = {
            "CT": CurrentTransformer,
            "PT": PT,
            "CVT": CVT,
        }[commissioning.instrument_type]
        if not isinstance(instrument, expected_type):
            raise DomainError(
                code="PROTECTION_COMMISSIONING_INSTRUMENT_TYPE_MISMATCH",
                message="Commissioning instrument type does not match authoritative Core equipment.",
                details={"binding_id": previous.binding_id, "instrument_id": commissioning.instrument_id,
                         "expected_type": commissioning.instrument_type,
                         "actual_type": type(instrument).__name__},
            )
        diagnostics = commissioning.validate_binding(previous, channel)
        if diagnostics:
            raise DomainError(
                code="PROTECTION_INSTRUMENT_COMMISSIONING_INVALID",
                message="Commissioning evidence does not match the configured protection binding and channel.",
                details={"binding_id": previous.binding_id, "diagnostics": diagnostics},
            )
        # Build and validate the complete immutable replacement before touching
        # the aggregate. Retain the exact prior binding as the sole inverse.
        updated = previous.with_commissioning(commissioning)
        active.replace_measurement_binding(updated)
        try:
            transaction.record_undo(
                lambda previous=previous: active.replace_measurement_binding(previous)
            )
        except BaseException:
            # If the transaction journal refuses the inverse, compensate
            # immediately so no unjournaled commissioning snapshot survives.
            active.replace_measurement_binding(previous)
            raise
        return self._success(
            updated,
            f"Protection instrument commissioning recorded: {previous.binding_id}",
        )

    def bind_measurement(self, *, element_id: str, input_name: str, channel_id: str,
                         transaction: Transaction) -> ApplicationResult[ProtectionFunctionConfiguration]:
        """Atomically bind a MeasurementChannel to a configured Relay input.

        The project configuration and the live Relay input projection are
        changed under the same Application transaction.  The Relay remains
        physical Core truth; the configuration aggregate remains persistence
        authority for the association.
        """
        self._require_transaction(transaction)
        active = self._require_configuration()
        configuration = active.get(str(element_id).strip())
        normalized_input = str(input_name).strip()
        normalized_channel = str(channel_id).strip()
        if not normalized_input or not normalized_channel:
            raise ValueError("input_name and channel_id must be non-empty strings.")
        channels = self._measurement_channel_provider() if self._measurement_channel_provider is not None else {}
        try:
            channel = channels[normalized_channel]
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_CHANNEL_NOT_FOUND",
                message=f"Measurement channel not found: {normalized_channel}",
                details={"channel_id": normalized_channel, "element_id": configuration.element_id},
            ) from exc
        network = self._network_provider() if self._network_provider is not None else None
        if network is None:
            raise RuntimeError("No active Network is available for protection measurement binding.")
        relay = network.get_by_id("relay", configuration.relay_id)
        previous_configuration = configuration
        try:
            previous_channel = relay.get_input(normalized_input)
        except KeyError:
            previous_channel = None
        next_inputs = dict(configuration.input_channel_ids)
        next_inputs[normalized_input] = normalized_channel
        next_configuration = ProtectionFunctionConfiguration(
            element_id=configuration.element_id,
            relay_id=configuration.relay_id,
            function_code=configuration.function_code,
            settings=configuration.settings,
            input_channel_ids=next_inputs,
            enabled=configuration.enabled,
            blocked=configuration.blocked,
            priority=configuration.priority,
            name=configuration.name,
            metadata=configuration.metadata,
            action_target_type=configuration.action_target_type,
            action_target_id=configuration.action_target_id,
            action_type=configuration.action_type,
        )
        self._validate_configuration(next_configuration)
        relay.bind_input(normalized_input, channel)
        active.replace(next_configuration)

        def undo() -> None:
            active.replace(previous_configuration)
            if previous_channel is None:
                relay.unbind_input(normalized_input)
            else:
                relay.bind_input(normalized_input, previous_channel)

        transaction.record_undo(undo)
        return self._success(
            next_configuration,
            f"Protection measurement bound: {configuration.element_id}:{normalized_input} -> {normalized_channel}",
        )

    def unbind_measurement(self, *, element_id: str, input_name: str,
                           transaction: Transaction) -> ApplicationResult[ProtectionFunctionConfiguration]:
        """Atomically remove a MeasurementChannel from one Relay input."""
        self._require_transaction(transaction)
        active = self._require_configuration()
        configuration = active.get(str(element_id).strip())
        normalized_input = str(input_name).strip()
        if not normalized_input:
            raise ValueError("input_name must be a non-empty string.")
        if normalized_input not in configuration.input_channel_ids:
            raise ResourceError(
                code="PROTECTION_INPUT_NOT_BOUND",
                message=f"Protection input is not bound: {normalized_input}",
                details={"element_id": configuration.element_id, "input_name": normalized_input},
            )
        network = self._network_provider() if self._network_provider is not None else None
        if network is None:
            raise RuntimeError("No active Network is available for protection measurement binding.")
        relay = network.get_by_id("relay", configuration.relay_id)
        previous_configuration = configuration
        try:
            previous_channel = relay.get_input(normalized_input)
        except KeyError:
            previous_channel = None
        next_inputs = dict(configuration.input_channel_ids)
        next_inputs.pop(normalized_input, None)
        next_configuration = ProtectionFunctionConfiguration(
            element_id=configuration.element_id,
            relay_id=configuration.relay_id,
            function_code=configuration.function_code,
            settings=configuration.settings,
            input_channel_ids=next_inputs,
            enabled=configuration.enabled,
            blocked=configuration.blocked,
            priority=configuration.priority,
            name=configuration.name,
            metadata=configuration.metadata,
            action_target_type=configuration.action_target_type,
            action_target_id=configuration.action_target_id,
            action_type=configuration.action_type,
        )
        self._validate_configuration(next_configuration)
        relay.unbind_input(normalized_input)
        active.replace(next_configuration)

        def undo() -> None:
            active.replace(previous_configuration)
            if previous_channel is not None:
                relay.bind_input(normalized_input, previous_channel)

        transaction.record_undo(undo)
        return self._success(
            next_configuration,
            f"Protection measurement unbound: {configuration.element_id}:{normalized_input}",
        )

    def create_measurement_binding(
        self,
        *,
        binding: ProtectionMeasurementBinding,
        transaction: Transaction,
    ) -> ApplicationResult[ProtectionMeasurementBinding]:
        """Create one new element/input-scoped source binding transactionally."""
        self._require_transaction(transaction)
        return self._persist_measurement_binding(
            binding=binding, transaction=transaction, replace_existing=False
        )

    def rebind_measurement_binding(
        self,
        *,
        binding: ProtectionMeasurementBinding,
        transaction: Transaction,
    ) -> ApplicationResult[ProtectionMeasurementBinding]:
        """Explicitly re-resolve and transactionally replace one existing source association."""
        self._require_transaction(transaction)
        return self._persist_measurement_binding(
            binding=binding, transaction=transaction, replace_existing=True
        )

    def _persist_measurement_binding(
        self,
        *,
        binding: ProtectionMeasurementBinding,
        transaction: Transaction,
        replace_existing: bool,
    ) -> ApplicationResult[ProtectionMeasurementBinding]:
        """Validate a candidate binding and atomically create or replace its persisted value."""
        self._require_transaction(transaction)
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be ProtectionMeasurementBinding.")
        active = self._require_configuration()
        element = active.get(binding.protection_element_id)
        residual = element.residual_current_input
        residual_binding_ids = frozenset()
        if residual is not None:
            residual_binding_ids = (
                frozenset((residual.phase_binding_ids or {}).values())
                if residual.mode == "THREE_PHASE_SUM"
                else frozenset((residual.direct_binding_id,))
            )
        is_residual_source = (
            element.function_code in {"50N", "51N", "64"}
            and binding.relay_input_id == "residual_current"
            and binding.binding_id in residual_binding_ids
        )
        if (
            not is_residual_source
            and element.input_channel_ids.get(binding.relay_input_id) != binding.channel_id
        ):
            raise DomainError(
                code="PROTECTION_MEASUREMENT_BINDING_INPUT_MISMATCH",
                message="Measurement binding does not match the configured element input channel or explicit residual-current source membership.",
                details={
                    "element_id": binding.protection_element_id,
                    "input_name": binding.relay_input_id,
                    "channel_id": binding.channel_id,
                },
            )
        channels = self._measurement_channel_provider() if self._measurement_channel_provider is not None else {}
        channel = channels.get(binding.channel_id)
        if channel is None:
            raise ResourceError(
                code="PROTECTION_CHANNEL_NOT_FOUND",
                message=f"Measurement channel not found: {binding.channel_id}",
                details={"channel_id": binding.channel_id},
            )
        network = self._network_provider() if self._network_provider is not None else None
        if network is None:
            raise RuntimeError("No active Network is available for protection measurement binding.")
        try:
            source_equipment = network.get_by_identity(binding.source_equipment_id)
            instrument = network.get_by_identity(binding.instrument_id)
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_MEASUREMENT_SOURCE_NOT_FOUND",
                message="Protection measurement source equipment or physical instrument is not in the active Network.",
                details={
                    "source_equipment_id": binding.source_equipment_id,
                    "instrument_id": binding.instrument_id,
                },
            ) from exc
        if source_equipment is None or instrument is None:
            raise ResourceError(
                code="PROTECTION_MEASUREMENT_SOURCE_NOT_FOUND",
                message="Protection measurement source equipment or physical instrument is not in the active Network.",
                details={
                    "source_equipment_id": binding.source_equipment_id,
                    "instrument_id": binding.instrument_id,
                },
            )
        source_reference = binding.source_endpoint_reference
        if source_reference.is_terminal:
            source_type = str(getattr(source_equipment, "TYPE", "")).strip().lower()
            if source_reference.equipment_type.value != source_type:
                raise DomainError(
                    code="PROTECTION_MEASUREMENT_TERMINAL_TYPE_MISMATCH",
                    message="Source terminal reference equipment type does not match the active source equipment.",
                    details={"source_equipment_id": binding.source_equipment_id},
                )
            source_roles = {getattr(item, "role", None) for item in getattr(source_equipment, "terminals", ())}
            if source_reference.terminal_role not in source_roles:
                raise DomainError(
                    code="PROTECTION_MEASUREMENT_TERMINAL_NOT_FOUND",
                    message="Source terminal reference is not a terminal of the active source equipment.",
                    details={
                        "source_equipment_id": binding.source_equipment_id,
                        "terminal_role": source_reference.terminal_role,
                    },
                )
        elif source_reference.is_bus:
            if not isinstance(source_equipment, Bus):
                raise DomainError(
                    code="PROTECTION_MEASUREMENT_BUS_SOURCE_INVALID",
                    message="A Bus attachment measurement source must identify an authoritative Core Bus.",
                    details={"source_equipment_id": binding.source_equipment_id},
                )
            if not is_canonical_bus_attachment_id(source_reference.attachment_id):
                raise DomainError(
                    code="PROTECTION_MEASUREMENT_BUS_ATTACHMENT_INVALID",
                    message="Bus measurement source must use a canonical Bus attachment slot.",
                    details={
                        "bus_id": source_equipment.id,
                        "attachment_id": source_reference.attachment_id,
                    },
                )
        instrument_type = str(getattr(instrument, "TYPE", "")).strip().upper()
        measurement_type = binding.measurement_type.strip().lower()
        if measurement_type == "current":
            if not isinstance(instrument, CurrentTransformer):
                raise DomainError(
                    code="PROTECTION_CURRENT_INSTRUMENT_INVALID",
                    message="Current measurement binding requires an authoritative CurrentTransformer.",
                    details={"instrument_id": binding.instrument_id},
                )
            resolver = ConnectivityResolver(network)
            if source_reference.is_bus:
                selected_endpoint = TopologyEndpointReference.from_bus(source_reference)
                if binding.electrical_side.strip().lower() != "bus":
                    raise DomainError(
                        code="PROTECTION_CURRENT_BUS_SIDE_REQUIRED",
                        message="A Bus-side CT current association must explicitly declare electrical_side='bus'.",
                        details={"bus_id": source_equipment.id, "electrical_side": binding.electrical_side},
                    )
            else:
                selected_endpoint = TopologyEndpointReference.from_terminal(source_reference)
                if isinstance(source_equipment, Branch):
                    side = binding.electrical_side.strip().lower()
                    expected_role = {"from": "FROM", "to": "TO"}.get(side)
                    if expected_role is None or source_reference.terminal_role != expected_role:
                        raise DomainError(
                            code="PROTECTION_CURRENT_BRANCH_SIDE_MISMATCH",
                            message="Branch current association must explicitly identify the matching FROM or TO terminal.",
                            details={
                                "branch_id": binding.source_equipment_id,
                                "electrical_side": binding.electrical_side,
                                "terminal_role": source_reference.terminal_role,
                            },
                        )
                elif binding.electrical_side.strip().lower() != "equipment":
                    raise DomainError(
                        code="PROTECTION_CURRENT_EQUIPMENT_SIDE_REQUIRED",
                        message="An equipment-terminal CT association must explicitly declare electrical_side='equipment'; the exact terminal role remains part of the endpoint reference.",
                        details={
                            "equipment_id": source_equipment.id,
                            "terminal_role": source_reference.terminal_role,
                            "electrical_side": binding.electrical_side,
                        },
                    )
            try:
                primary_references = {
                    role: EndpointReference.terminal(
                        equipment_type=EquipmentType("ct"),
                        equipment_id=instrument.id,
                        terminal_role=role,
                    )
                    for role in ("P1", "P2")
                }
                primary_component_values = {
                    role: resolver.topology_component(
                        TopologyEndpointReference.from_terminal(reference)
                    )
                    for role, reference in primary_references.items()
                }
                primary_components = {
                    role: set(component)
                    for role, component in primary_component_values.items()
                }
            except (TypeError, ValueError, KeyError) as exc:
                raise DomainError(
                    code="PROTECTION_CT_PRIMARY_TOPOLOGY_INVALID",
                    message="CT P1/P2 and the selected measurement endpoint must resolve through canonical SimpleWire connectivity.",
                    details={
                        "source_equipment_id": binding.source_equipment_id,
                        "instrument_id": binding.instrument_id,
                        "reason": str(exc),
                    },
                ) from exc
            if primary_components["P1"] == primary_components["P2"]:
                raise DomainError(
                    code="PROTECTION_CT_PRIMARY_TOPOLOGY_NOT_SERIES",
                    message="CT P1 and P2 must resolve to separate SimpleWire topology components; a CT must be inserted in series.",
                    details={"instrument_id": binding.instrument_id},
                )
            matching_ct_roles = tuple(
                role for role, component in primary_components.items()
                if selected_endpoint in component
            )
            if len(matching_ct_roles) != 1:
                raise DomainError(
                    code="PROTECTION_CT_MEASUREMENT_ASSOCIATION_AMBIGUOUS",
                    message="The explicitly selected Branch, equipment terminal or Bus attachment must belong to exactly one CT primary SimpleWire component.",
                    details={
                        "source_equipment_id": binding.source_equipment_id,
                        "instrument_id": binding.instrument_id,
                        "source_endpoint": str(source_reference),
                        "matching_ct_primary_roles": matching_ct_roles,
                    },
                )
            resolved_primary_side = matching_ct_roles[0]
            resolved_component_fingerprint = self._ct_primary_component_fingerprint(
                primary_component_values[resolved_primary_side]
            )
            if (
                binding.instrument_primary_side is not None
                and binding.instrument_primary_side != resolved_primary_side
            ):
                raise DomainError(
                    code="PROTECTION_CT_PRIMARY_SIDE_STALE",
                    message="Persisted CT primary-side association no longer matches the selected source endpoint; explicit rebind is required.",
                    details={
                        "instrument_id": binding.instrument_id,
                        "persisted_primary_side": binding.instrument_primary_side,
                        "resolved_primary_side": resolved_primary_side,
                    },
                )
            if (
                binding.instrument_primary_component_fingerprint is not None
                and binding.instrument_primary_component_fingerprint != resolved_component_fingerprint
            ):
                raise DomainError(
                    code="PROTECTION_CT_PRIMARY_COMPONENT_STALE",
                    message="CT primary component membership changed; explicit transactional rebind is required.",
                    details={
                        "instrument_id": binding.instrument_id,
                        "instrument_primary_side": resolved_primary_side,
                        "persisted_fingerprint": binding.instrument_primary_component_fingerprint,
                        "resolved_fingerprint": resolved_component_fingerprint,
                    },
                )
            binding = replace(
                binding,
                instrument_primary_side=resolved_primary_side,
                instrument_primary_component_fingerprint=resolved_component_fingerprint,
            )
            expected_types = {"CT"}
            ratio_attribute = "ratio"
        elif measurement_type == "voltage":
            expected_types = {"PT", "CVT"}
            ratio_attribute = "voltage_ratio"
            if instrument_type in expected_types:
                primary_roles = {
                    "PT": ("primary_a", "primary_b"),
                    "CVT": ("H1", "H2"),
                }[instrument_type]
                resolver = ConnectivityResolver(network)
                if source_reference.is_bus:
                    selected_topology_endpoint = TopologyEndpointReference.from_bus(source_reference)
                else:
                    selected_topology_endpoint = TopologyEndpointReference.from_terminal(source_reference)
                try:
                    primary_components = {
                        role: set(
                            resolver.topology_component(
                                TopologyEndpointReference.from_terminal(
                                    EndpointReference.terminal(
                                        equipment_type=EquipmentType(instrument_type.lower()),
                                        equipment_id=instrument.id,
                                        terminal_role=role,
                                    )
                                )
                            )
                        )
                        for role in primary_roles
                    }
                except (TypeError, ValueError, KeyError) as exc:
                    raise DomainError(
                        code="PROTECTION_VOLTAGE_PRIMARY_TOPOLOGY_INVALID",
                        message="PT/CVT primary terminals and the selected voltage source must resolve through canonical Core connectivity.",
                        details={
                            "instrument_id": binding.instrument_id,
                            "source_endpoint": str(source_reference),
                            "reason": str(exc),
                        },
                    ) from exc
                matching_primary_roles = tuple(
                    role for role, component in primary_components.items()
                    if selected_topology_endpoint in component
                )
                if (
                    len(matching_primary_roles) != 1
                    or primary_components[primary_roles[0]] == primary_components[primary_roles[1]]
                ):
                    raise DomainError(
                        code="PROTECTION_VOLTAGE_PRIMARY_ASSOCIATION_INVALID",
                        message="The selected Bus/line endpoint must connect to exactly one PT/CVT primary terminal; the two primary terminals must remain on distinct topology components.",
                        details={
                            "instrument_id": binding.instrument_id,
                            "source_endpoint": str(source_reference),
                            "matching_primary_roles": matching_primary_roles,
                        },
                    )
        else:
            raise DomainError(
                code="PROTECTION_MEASUREMENT_TYPE_UNSUPPORTED",
                message=f"Unsupported physical measurement type: {binding.measurement_type!r}",
                details={"measurement_type": binding.measurement_type},
            )
        if instrument_type not in expected_types:
            raise DomainError(
                code="PROTECTION_MEASUREMENT_INSTRUMENT_TYPE_MISMATCH",
                message="Physical instrument type does not match the measurement quantity.",
                details={
                    "instrument_id": binding.instrument_id,
                    "instrument_type": instrument_type,
                    "measurement_type": measurement_type,
                },
            )
        try:
            actual_ratio = float(getattr(instrument, ratio_attribute))
        except (AttributeError, TypeError, ValueError) as exc:
            raise DomainError(
                code="PROTECTION_MEASUREMENT_RATIO_UNAVAILABLE",
                message="Physical instrument does not expose the required authoritative ratio.",
                details={"instrument_id": binding.instrument_id, "ratio_attribute": ratio_attribute},
            ) from exc
        if not isfinite(actual_ratio) or abs(actual_ratio - binding.instrument_ratio) > max(1e-9, actual_ratio * 1e-9):
            raise DomainError(
                code="PROTECTION_MEASUREMENT_RATIO_MISMATCH",
                message="Persisted instrument ratio does not match the authoritative physical instrument ratio.",
                details={
                    "instrument_id": binding.instrument_id,
                    "configured_ratio": binding.instrument_ratio,
                    "physical_ratio": actual_ratio,
                },
            )
        secondary_terminal = getattr(channel, "source_terminal", None)
        secondary_roles = {
            "CT": {"S1", "S2"},
            "PT": {"secondary_a", "secondary_b"},
            "CVT": {"X1", "X2"},
        }[instrument_type]
        if (
            secondary_terminal is None
            or not getattr(secondary_terminal, "is_terminal", False)
            or secondary_terminal.equipment_id != binding.instrument_id
            or secondary_terminal.terminal_role not in secondary_roles
            or secondary_terminal.terminal_role not in {
                getattr(item, "role", None) for item in getattr(instrument, "terminals", ())
            }
        ):
            raise DomainError(
                code="PROTECTION_MEASUREMENT_SECONDARY_TERMINAL_MISMATCH",
                message="MeasurementChannel must reference a secondary terminal belonging to the configured physical instrument.",
                details={
                    "channel_id": binding.channel_id,
                    "instrument_id": binding.instrument_id,
                    "secondary_terminal": str(secondary_terminal) if secondary_terminal is not None else None,
                },
            )
        channel_signal = str(getattr(getattr(channel, "signal_type", None), "value", "")).strip().lower()
        if channel_signal != measurement_type:
            raise DomainError(
                code="PROTECTION_MEASUREMENT_CHANNEL_TYPE_MISMATCH",
                message="MeasurementChannel signal type does not match the declared physical measurement type.",
                details={
                    "channel_id": binding.channel_id,
                    "channel_signal_type": channel_signal,
                    "measurement_type": measurement_type,
                },
            )
        channel_phase = str(getattr(getattr(channel, "phase", None), "value", "")).strip().upper()
        binding_phase = binding.phase_or_sequence.strip().upper()
        if not channel_phase or binding_phase != channel_phase:
            raise DomainError(
                code="PROTECTION_MEASUREMENT_CHANNEL_PHASE_MISMATCH",
                message="Protection measurement binding phase/sequence must exactly match the physical secondary MeasurementChannel phase/sequence.",
                details={
                    "binding_id": binding.binding_id,
                    "channel_id": binding.channel_id,
                    "binding_phase_or_sequence": binding_phase,
                    "channel_phase_or_sequence": channel_phase or None,
                },
            )
        relay = network.get_by_id("relay", element.relay_id)
        relay_input = relay.get_input(binding.relay_input_id)
        if relay_input.channel_id != binding.channel_id or relay_input.channel is not channel:
            raise DomainError(
                code="PROTECTION_MEASUREMENT_BINDING_RUNTIME_MISMATCH",
                message="Persisted measurement binding does not match the active RelayInput channel reference.",
                details={
                    "element_id": element.element_id,
                    "input_name": binding.relay_input_id,
                    "channel_id": binding.channel_id,
                },
            )
        previous_binding = None
        if replace_existing:
            try:
                previous_binding = active.get_measurement_binding(binding.binding_id)
            except KeyError as exc:
                raise ResourceError(
                    code="PROTECTION_MEASUREMENT_BINDING_NOT_FOUND",
                    message=f"Protection measurement binding not found: {binding.binding_id}",
                    details={"binding_id": binding.binding_id},
                ) from exc
            if (
                previous_binding.protection_element_id != binding.protection_element_id
                or previous_binding.relay_input_id != binding.relay_input_id
                or previous_binding.channel_id != binding.channel_id
                or previous_binding.instrument_id != binding.instrument_id
            ):
                raise DomainError(
                    code="PROTECTION_MEASUREMENT_REBIND_IDENTITY_MISMATCH",
                    message="Explicit rebind must preserve the owning element, relay input, channel and physical instrument identities.",
                    details={"binding_id": binding.binding_id},
                )
            if (
                binding.instrument_primary_side is not None
                or binding.instrument_primary_component_fingerprint is not None
            ):
                raise DomainError(
                    code="PROTECTION_MEASUREMENT_REBIND_MUST_RESOLVE",
                    message="Explicit rebind must submit an unassociated immutable binding candidate so the active topology is resolved afresh.",
                    details={"binding_id": binding.binding_id},
                )
            active.replace_measurement_binding(binding)
            transaction.record_undo(
                lambda previous=previous_binding: active.replace_measurement_binding(previous)
            )
        else:
            active.add_measurement_binding(binding)
            transaction.record_undo(lambda: active.remove_measurement_binding(binding.binding_id))
        return ApplicationResult.success_result(
            value=binding,
            message=(
                f"Protection source binding rebound: {binding.binding_id}"
                if replace_existing
                else f"Protection source binding created: {binding.binding_id}"
            ),
            metadata={
                "object_type": "protection_measurement_binding",
                "object_id": binding.binding_id,
                "element_id": binding.protection_element_id,
                "input_name": binding.relay_input_id,
                "instrument_primary_side": binding.instrument_primary_side,
                "instrument_primary_component_fingerprint": binding.instrument_primary_component_fingerprint,
                "rebound": replace_existing,
            },
        )

    @staticmethod
    def _network_identity_set(items: Any) -> frozenset[str]:
        identities = set()
        for item in tuple(items or ()):
            value = getattr(item, "id", None)
            if not isinstance(value, str) or not value.strip():
                value = getattr(item, "object_id", None)
            if isinstance(value, str) and value.strip():
                identities.add(value.strip())
        return frozenset(identities)

    @staticmethod
    def _protection_zone_equipment_components(
        resolver: ConnectivityResolver,
        equipment: Any,
    ) -> tuple[frozenset[TopologyEndpointReference], ...]:
        """Resolve explicit terminal components, including direct Bus attachments."""
        resolved = resolver.resolve()
        bus_references_by_id: dict[str, set[TopologyEndpointReference]] = {}
        for source, targets in resolved.topology_adjacency:
            for reference in (source, *targets):
                if reference.is_bus:
                    bus_references_by_id.setdefault(
                        str(reference.bus_reference.object_id), set()
                    ).add(reference)

        if isinstance(equipment, Bus):
            references = bus_references_by_id.get(str(equipment.id), set())
            return tuple(
                frozenset(resolver.topology_component(reference))
                for reference in sorted(references, key=str)
            )

        raw_type = str(getattr(equipment, "element_type", "")).strip().lower()
        # Branch subclasses inherit ElectricalObject.TYPE; match the canonical
        # Network topology builder's concrete-class fallback for Line/Cable.
        if raw_type == "electrical_object":
            raw_type = type(equipment).__name__.strip().lower()
        equipment_type = EquipmentType(raw_type)
        components: list[frozenset[TopologyEndpointReference]] = []
        for terminal in tuple(getattr(equipment, "terminals", ())):
            if terminal.owner is not equipment:
                raise ValueError(
                    "Equipment terminal owner does not match the canonical equipment identity."
                )
            endpoint = EndpointReference.terminal(
                equipment_type=equipment_type,
                equipment_id=equipment.id,
                terminal_role=terminal.role,
            )
            topology_endpoint = TopologyEndpointReference.from_terminal(endpoint)
            component = set(resolver.topology_component(topology_endpoint))
            # A terminal may attach directly to a Bus without a SimpleWire Bus
            # vertex. Include the canonical Bus-attachment components for that
            # exact Bus so direct attachments and SimpleWire paths share one
            # physical boundary identity.
            for bus_id in resolver.bus_ids_for_terminal(topology_endpoint):
                for bus_reference in bus_references_by_id.get(str(bus_id), ()):
                    component.update(resolver.topology_component(bus_reference))
            components.append(frozenset(component))
        return tuple(components)

    @staticmethod
    def _protection_zone_component_bus_ids(
        snapshot: Any,
        component: Any,
    ) -> tuple[str, ...]:
        """Project exact topology endpoints onto their canonical attached Buses."""
        attachment_bus = {
            (item.equipment_id, item.terminal_role): item.bus_id
            for item in tuple(getattr(snapshot, "equipment_bus_attachments", ()))
        }
        bus_ids: set[str] = set()
        for endpoint in tuple(component):
            if endpoint.is_bus:
                bus_ids.add(str(endpoint.bus_reference.object_id))
            elif endpoint.is_terminal:
                terminal = endpoint.terminal_reference
                bus_id = attachment_bus.get((terminal.object_id, terminal.terminal_role))
                if isinstance(bus_id, str) and bus_id:
                    bus_ids.add(bus_id)
        return tuple(sorted(bus_ids))

    @staticmethod
    def _protection_zone_binding_component(
        resolver: ConnectivityResolver,
        binding: ProtectionMeasurementBinding,
    ) -> frozenset[TopologyEndpointReference]:
        endpoint = binding.source_endpoint_reference
        topology_endpoint = (
            TopologyEndpointReference.from_bus(endpoint)
            if endpoint.is_bus
            else TopologyEndpointReference.from_terminal(endpoint)
        )
        return frozenset(resolver.topology_component(topology_endpoint))

    def _validate_protection_zone_target(
        self, zone: ProtectionZoneConfiguration
    ) -> None:
        active = self._require_configuration()
        if zone.project_id != active.project_id:
            raise DomainError(
                code="PROTECTION_ZONE_PROJECT_MISMATCH",
                message="Protection zone belongs to a different active project.",
                details={"zone_id": zone.zone_id, "zone_project_id": zone.project_id,
                         "active_project_id": active.project_id},
            )
        network = self._network_provider() if self._network_provider is not None else None
        if network is None:
            raise DomainError(
                code="PROTECTION_ZONE_NETWORK_UNAVAILABLE",
                message="Protection zone authoring requires the authoritative Core Network.",
                details={"zone_id": zone.zone_id},
            )
        try:
            protected_object = network.get_by_identity(zone.protected_object_id)
        except (KeyError, LookupError, ValueError) as exc:
            raise ResourceError(
                code="PROTECTION_ZONE_TARGET_NOT_FOUND",
                message="Protection zone protected object is not present in the active Core Network.",
                details={"zone_id": zone.zone_id, "protected_object_id": zone.protected_object_id},
            ) from exc
        actual_type = str(
            getattr(protected_object, "TYPE", getattr(protected_object, "element_type", ""))
        ).strip().lower()
        accepted_types = {actual_type} if actual_type else set()
        # Branch is the Core abstraction for line/cable equipment. Preserve
        # its generic protected-object identity even when a concrete subclass
        # exposes a more specific TYPE (or no TYPE field at all).
        if isinstance(protected_object, Bus):
            accepted_types.add("bus")
        if isinstance(protected_object, Branch):
            accepted_types.add("branch")
        if zone.protected_object_type not in accepted_types:
            raise DomainError(
                code="PROTECTION_ZONE_TARGET_TYPE_MISMATCH",
                message="Protection zone target type does not match the authoritative Core object.",
                details={"zone_id": zone.zone_id, "expected_type": zone.protected_object_type,
                         "actual_types": tuple(sorted(item for item in accepted_types if item))},
            )
        relay_ids = self._network_identity_set(getattr(network, "relays", ()))
        missing_relays = tuple(sorted(set(zone.relay_ids) - relay_ids))
        if missing_relays:
            raise ResourceError(
                code="PROTECTION_ZONE_RELAY_NOT_FOUND",
                message="Protection zone references Relay equipment absent from the active Core Network.",
                details={"zone_id": zone.zone_id, "missing_relay_ids": missing_relays},
            )
        breaker_ids = self._network_identity_set(getattr(network, "breakers", ()))
        missing_trip_targets = tuple(sorted(set(zone.trip_target_ids) - breaker_ids))
        if missing_trip_targets:
            raise ResourceError(
                code="PROTECTION_ZONE_TRIP_TARGET_NOT_FOUND",
                message="Protection zone trip targets must resolve to active Core Breakers.",
                details={"zone_id": zone.zone_id, "missing_trip_target_ids": missing_trip_targets},
            )

        # Commissioning is revision-bound and requires a rebuilt, valid
        # authoritative topology snapshot.
        if zone.commissioned:
            current_revision = getattr(network, "topology_revision", None)
            if (
                not bool(getattr(network, "topology_valid", False))
                or bool(getattr(network, "topology_dirty", True))
                or isinstance(current_revision, bool)
                or not isinstance(current_revision, int)
                or zone.topology_revision != current_revision
            ):
                raise DomainError(
                    code="PROTECTION_ZONE_TOPOLOGY_STALE",
                    message="Protection zone commissioning requires the current, valid authoritative topology revision.",
                    details={
                        "zone_id": zone.zone_id,
                        "recorded_topology_revision": zone.topology_revision,
                        "current_topology_revision": current_revision,
                        "topology_valid": bool(getattr(network, "topology_valid", False)),
                        "topology_dirty": bool(getattr(network, "topology_dirty", True)),
                    },
                )

            member_elements = tuple(
                active.get(element_id) for element_id in zone.protection_element_ids
            )
            member_element_ids = {element.element_id for element in member_elements}
            expected_relay_ids = {element.relay_id for element in member_elements}
            if expected_relay_ids != set(zone.relay_ids):
                raise DomainError(
                    code="PROTECTION_ZONE_RELAY_MAPPING_MISMATCH",
                    message="Protection zone relay membership must exactly match its member Protection functions.",
                    details={
                        "zone_id": zone.zone_id,
                        "configured_relay_ids": tuple(sorted(zone.relay_ids)),
                        "protection_relay_ids": tuple(sorted(expected_relay_ids)),
                    },
                )

            expected_trip_targets = set()
            for element in member_elements:
                if (
                    element.action_target_type != "breaker"
                    or element.action_type not in {"trip", "open"}
                    or not element.action_target_id
                ):
                    raise DomainError(
                        code="PROTECTION_ZONE_ACTION_MAPPING_INCOMPLETE",
                        message="Every commissioned zone Protection function must explicitly map to a supported breaker trip/open action.",
                        details={"zone_id": zone.zone_id, "element_id": element.element_id},
                    )
                expected_trip_targets.add(element.action_target_id)
            if expected_trip_targets != set(zone.trip_target_ids):
                raise DomainError(
                    code="PROTECTION_ZONE_TRIP_TARGET_MAPPING_MISMATCH",
                    message="Commissioned zone trip targets must exactly match its member functions' explicit action targets.",
                    details={
                        "zone_id": zone.zone_id,
                        "configured_trip_target_ids": tuple(sorted(zone.trip_target_ids)),
                        "protection_action_target_ids": tuple(sorted(expected_trip_targets)),
                    },
                )

            bindings = tuple(
                active.get_measurement_binding(binding_id)
                for binding_id in zone.measurement_binding_ids
            )
            if not bindings or any(
                binding.measurement_type.strip().lower() != "current"
                for binding in bindings
            ):
                raise DomainError(
                    code="PROTECTION_ZONE_MEASUREMENT_BOUNDARY_INVALID",
                    message="A commissioned zone requires current-measurement boundary bindings.",
                    details={"zone_id": zone.zone_id, "binding_ids": zone.measurement_binding_ids},
                )
            foreign_bindings = tuple(
                binding.binding_id for binding in bindings
                if binding.protection_element_id not in member_element_ids
            )
            if foreign_bindings:
                raise DomainError(
                    code="PROTECTION_ZONE_MEASUREMENT_OWNER_MISMATCH",
                    message="Every zone measurement binding must belong to a Protection function in that zone.",
                    details={"zone_id": zone.zone_id, "binding_ids": foreign_bindings},
                )

            diagnostics = self.validate_measurement_binding_associations(network)
            for binding in bindings:
                prefix = (
                    f"binding={binding.binding_id!r}, "
                    f"element={binding.protection_element_id!r}:"
                )
                matching = tuple(item for item in diagnostics if item.startswith(prefix))
                if matching:
                    raise DomainError(
                        code="PROTECTION_ZONE_MEASUREMENT_ASSOCIATION_INVALID",
                        message="A commissioned zone contains a stale or unqualified CT measurement association.",
                        details={
                            "zone_id": zone.zone_id,
                            "binding_id": binding.binding_id,
                            "diagnostics": matching,
                        },
                    )

            bindings_by_element = {
                element.element_id: tuple(
                    binding for binding in bindings
                    if binding.protection_element_id == element.element_id
                )
                for element in member_elements
            }
            uncovered_elements = tuple(
                element_id for element_id, element_bindings in bindings_by_element.items()
                if not element_bindings
            )
            if uncovered_elements:
                raise DomainError(
                    code="PROTECTION_ZONE_ELEMENT_BOUNDARY_UNCOVERED",
                    message="Every commissioned Protection function requires an explicit current-measurement boundary binding.",
                    details={"zone_id": zone.zone_id, "protection_element_ids": uncovered_elements},
                )

            try:
                resolver = ConnectivityResolver(network)
                protected_components = self._protection_zone_equipment_components(
                    resolver, protected_object
                )
                protected_endpoints = frozenset(
                    endpoint for component in protected_components for endpoint in component
                )
                if not protected_endpoints:
                    raise DomainError(
                        code="PROTECTION_ZONE_PROTECTED_OBJECT_UNCONNECTED",
                        message="The protected object has no explicit endpoint in the authoritative topology graph.",
                        details={"zone_id": zone.zone_id, "protected_object_id": zone.protected_object_id},
                    )
                # The feeder root is an authored, exact topology endpoint.
                # Reuse the canonical snapshot resolver; never infer upstream from
                # display order, equipment names or unordered connectivity sets.
                snapshot = getattr(network, "topology_snapshot", None)
                if snapshot is None or zone.feeder_root_endpoint is None:
                    raise DomainError(
                        code="PROTECTION_ZONE_FEEDER_ROOT_UNAVAILABLE",
                        message="Commissioning requires a current topology snapshot and explicit feeder-root endpoint.",
                        details={"zone_id": zone.zone_id},
                    )
                try:
                    feeder_sequence = snapshot.resolve_ct_feeder_sequence(zone.feeder_root_endpoint)
                except (TypeError, ValueError) as exc:
                    raise DomainError(
                        code="PROTECTION_ZONE_FEEDER_SEQUENCE_INVALID",
                        message="The authored feeder root does not resolve to one unambiguous ordered CT sequence.",
                        details={"zone_id": zone.zone_id, "reason": str(exc)},
                    ) from exc
                if (
                    feeder_sequence.project_id != active.project_id
                    or feeder_sequence.topology_revision != current_revision
                    or feeder_sequence.activation_generation != getattr(snapshot, "activation_generation", None)
                ):
                    raise DomainError(
                        code="PROTECTION_ZONE_FEEDER_SEQUENCE_STALE",
                        message="Resolved CT feeder sequence provenance does not match the active project topology.",
                        details={"zone_id": zone.zone_id, "sequence_revision": feeder_sequence.topology_revision,
                                 "current_revision": current_revision},
                    )
                resolved_ct_ids = tuple(step.equipment_id for step in feeder_sequence.steps)
                if resolved_ct_ids != zone.expected_ct_sequence_ids:
                    raise DomainError(
                        code="PROTECTION_ZONE_CT_SEQUENCE_MISMATCH",
                        message="Commissioned CT order must exactly match the ordered feeder-root topology resolution.",
                        details={"zone_id": zone.zone_id, "configured_ct_sequence": zone.expected_ct_sequence_ids,
                                 "resolved_ct_sequence": resolved_ct_ids},
                    )
                bound_ct_ids = {binding.instrument_id for binding in bindings}
                if set(resolved_ct_ids) != bound_ct_ids:
                    raise DomainError(
                        code="PROTECTION_ZONE_CT_SEQUENCE_BINDING_MISMATCH",
                        message="The ordered feeder CT sequence must cover exactly the zone's commissioned CT bindings.",
                        details={"zone_id": zone.zone_id, "sequence_ct_ids": resolved_ct_ids,
                                 "bound_ct_ids": tuple(sorted(bound_ct_ids))},
                    )

                # Continue from the downstream side of the last root-ordered
                # CT. A component-overlap check alone cannot establish feeder
                # direction or prove that declared trip breakers lie on the
                # actual root-to-protected-object route.
                downstream_component = feeder_sequence.steps[-1].exit_component
                downstream_bus_ids = self._protection_zone_component_bus_ids(
                    snapshot, downstream_component
                )
                protected_bus_ids = self._protection_zone_component_bus_ids(
                    snapshot, protected_endpoints
                )
                if len(downstream_bus_ids) != 1 or not protected_bus_ids:
                    raise DomainError(
                        code="PROTECTION_ZONE_FEEDER_BUS_BOUNDARY_UNAVAILABLE",
                        message="The final ordered CT exit and protected object must resolve to explicit canonical Bus boundaries.",
                        details={"zone_id": zone.zone_id,
                                 "downstream_bus_ids": downstream_bus_ids,
                                 "protected_bus_ids": protected_bus_ids},
                    )
                try:
                    # A two-terminal protected Branch/Transformer has two
                    # physical boundary Buses. Prove each exact terminal
                    # boundary from the rooted CT exit instead of choosing
                    # whichever terminal happens to be nearest.
                    feeder_bus_paths = tuple(
                        (
                            target_bus_id,
                            snapshot.resolve_unique_bus_path(
                                downstream_bus_ids[0], (target_bus_id,)
                            ),
                        )
                        for target_bus_id in protected_bus_ids
                    )
                except (TypeError, ValueError) as exc:
                    raise DomainError(
                        code="PROTECTION_ZONE_DIRECTIONAL_FEEDER_PATH_INVALID",
                        message="A unique conducting path from the downstream side of the ordered CT feeder sequence to every protected-object Bus boundary could not be proven.",
                        details={"zone_id": zone.zone_id,
                                 "downstream_bus_id": downstream_bus_ids[0],
                                 "protected_bus_ids": protected_bus_ids,
                                 "reason": str(exc)},
                    ) from exc
                feeder_path_pairs = {
                    frozenset((left, right))
                    for _, bus_path in feeder_bus_paths
                    for left, right in zip(bus_path, bus_path[1:])
                }
                feeder_path_breakers = {
                    edge.equipment_id
                    for edge in snapshot.conductive_edges
                    if edge.equipment_type == "breaker"
                    and frozenset((edge.from_bus_id, edge.to_bus_id)) in feeder_path_pairs
                }
                missing_path_breakers = tuple(sorted(
                    set(zone.trip_target_ids) - feeder_path_breakers
                ))
                if missing_path_breakers:
                    raise DomainError(
                        code="PROTECTION_ZONE_TRIP_BREAKER_OUTSIDE_FEEDER_PATH",
                        message="Every declared Protection Zone trip Breaker must be a conducting edge on the unique feeder-root-to-protected-object path.",
                        details={"zone_id": zone.zone_id,
                                 "feeder_bus_paths": feeder_bus_paths,
                                 "path_breaker_ids": tuple(sorted(feeder_path_breakers)),
                                 "missing_trip_breaker_ids": missing_path_breakers},
                    )

                # Directional grading is explicit, pairwise and scenario-bound.
                for grading in zone.directional_grading:
                    if grading.primary_element_id not in member_element_ids or grading.backup_element_id not in member_element_ids:
                        raise DomainError(
                            code="PROTECTION_ZONE_GRADING_MEMBER_INVALID",
                            message="Directional grading relationships must reference two Protection elements in this zone.",
                            details={"zone_id": zone.zone_id, "evidence_id": grading.evidence_id},
                        )
                    primary = active.get(grading.primary_element_id)
                    backup = active.get(grading.backup_element_id)
                    for element in (primary, backup):
                        if not str(element.function_code).strip().upper().startswith("67"):
                            raise DomainError(
                                code="PROTECTION_ZONE_DIRECTIONAL_FUNCTION_REQUIRED",
                                message="Both primary and backup members of a directional grading relationship must be configured ANSI 67 directional functions.",
                                details={"zone_id": zone.zone_id, "element_id": element.element_id,
                                         "function_code": element.function_code, "scenario_id": grading.scenario_id},
                            )
                if not zone.directional_grading:
                    raise DomainError(
                        code="PROTECTION_ZONE_GRADING_EVIDENCE_MISSING",
                        message="Commissioning requires explicit primary/backup directional grading evidence.",
                        details={"zone_id": zone.zone_id},
                    )

                # Bind the authored grading assertions to the authoritative
                # Protection Study fault-scenario grades. A stored margin is
                # not accepted as proof unless it matches a completed study.
                if self._protection_study_result_provider is None:
                    raise DomainError(
                        code="PROTECTION_ZONE_STUDY_EVIDENCE_UNAVAILABLE",
                        message="Directional grading commissioning requires the active-project Protection Study result provider.",
                        details={"zone_id": zone.zone_id},
                    )
                study = self._protection_study_result_provider(active.project_id)
                if (
                    study is None
                    or getattr(study, "project_id", None) != active.project_id
                    or getattr(study, "topology_revision", None) != current_revision
                    or getattr(study, "measurement_snapshot_evaluated", True)
                    or not getattr(study, "fault_scenarios", ())
                ):
                    raise DomainError(
                        code="PROTECTION_ZONE_STUDY_EVIDENCE_STALE",
                        message="A current, project-matched Protection Study with explicit fault scenarios is required.",
                        details={"zone_id": zone.zone_id, "project_id": active.project_id,
                                 "topology_revision": current_revision},
                    )
                scenarios_by_id = {scenario.scenario_id: scenario for scenario in study.fault_scenarios}
                # Bind inverse-time zone relationships to the actual,
                # scenario-specific Protection Study CoordinationGrade. The
                # ANSI 67 evidence above remains a separate instantaneous
                # directional decision contract.
                member_configurations = {
                    item.element_id: item for item in active.elements
                    if item.element_id in member_element_ids
                }
                inverse_time_members = {
                    element_id for element_id, item in member_configurations.items()
                    if str(item.function_code).strip().upper() in {"51", "51N"}
                }
                if inverse_time_members and not zone.time_grading:
                    raise DomainError(
                        code="PROTECTION_ZONE_TIME_GRADING_MISSING",
                        message="A Protection Zone containing ANSI 51/51N members requires explicit primary/backup inverse-time grading relationships.",
                        details={"zone_id": zone.zone_id,
                                 "inverse_time_element_ids": tuple(sorted(inverse_time_members))},
                    )
                if not inverse_time_members and zone.time_grading:
                    raise DomainError(
                        code="PROTECTION_ZONE_TIME_GRADING_FUNCTION_INVALID",
                        message="Inverse-time CTI relationships may only reference configured ANSI 51/51N Protection functions.",
                        details={"zone_id": zone.zone_id},
                    )
                time_grade_keys: set[tuple[str, str, str]] = set()
                for relationship in zone.time_grading:
                    key = (relationship.primary_element_id, relationship.backup_element_id, relationship.scenario_id)
                    if key in time_grade_keys:
                        raise DomainError(
                            code="PROTECTION_ZONE_TIME_GRADING_DUPLICATE",
                            message="Duplicate inverse-time primary/backup/scenario relationship.",
                            details={"zone_id": zone.zone_id, "relationship": key},
                        )
                    time_grade_keys.add(key)
                    if relationship.primary_element_id not in inverse_time_members or relationship.backup_element_id not in inverse_time_members:
                        raise DomainError(
                            code="PROTECTION_ZONE_TIME_GRADING_MEMBER_INVALID",
                            message="Both primary and backup members of a time-grading relationship must be configured ANSI 51/51N functions in this zone.",
                            details={"zone_id": zone.zone_id,
                                     "primary_element_id": relationship.primary_element_id,
                                     "backup_element_id": relationship.backup_element_id},
                        )
                    if (
                        relationship.study_id != str(study.study_id)
                        or relationship.project_id != active.project_id
                        or relationship.activation_generation != study.activation_generation
                        or relationship.topology_revision != current_revision
                    ):
                        raise DomainError(
                            code="PROTECTION_ZONE_TIME_GRADING_PROVENANCE_STALE",
                            message="Inverse-time grading evidence must match the active project, activation, Protection Study and topology revision.",
                            details={"zone_id": zone.zone_id, "evidence_id": relationship.evidence_id},
                        )
                    scenario_result = scenarios_by_id.get(relationship.scenario_id)
                    if scenario_result is None or not scenario_result.relay_evaluation_completed or scenario_result.coordination_report is None:
                        raise DomainError(
                            code="PROTECTION_ZONE_TIME_GRADING_SCENARIO_UNAVAILABLE",
                            message="Inverse-time grading requires a completed coordination report for the exact fault scenario.",
                            details={"zone_id": zone.zone_id, "scenario_id": relationship.scenario_id},
                        )
                    matching_grades = tuple(
                        grade for grade in scenario_result.coordination_report.grades
                        if grade.downstream_function_id == relationship.primary_element_id
                        and grade.upstream_function_id == relationship.backup_element_id
                        and grade.scenario_id == relationship.scenario_id
                    )
                    if len(matching_grades) != 1:
                        raise DomainError(
                            code="PROTECTION_ZONE_TIME_GRADING_STUDY_GRADE_MISSING",
                            message="The Protection Study must contain exactly one authoritative IEC/IEEE CoordinationGrade for the declared primary/backup pair and scenario.",
                            details={"zone_id": zone.zone_id, "scenario_id": relationship.scenario_id,
                                     "primary_element_id": relationship.primary_element_id,
                                     "backup_element_id": relationship.backup_element_id,
                                     "matching_grades": len(matching_grades)},
                        )
                    grade = matching_grades[0]
                    expected_evidence_id = (
                        f"protection-study-cti:{study.study_id}:{relationship.scenario_id}:"
                        f"{relationship.primary_element_id}:{relationship.backup_element_id}"
                    )
                    if (
                        grade.status != "COORDINATED"
                        or grade.available_cti_s is None
                        or grade.downstream_operating_time_s is None
                        or grade.upstream_operating_time_s is None
                        or relationship.evidence_id != expected_evidence_id
                        or abs(grade.required_cti_s - relationship.required_cti_s) > 1e-9
                        or abs(grade.available_cti_s - relationship.evaluated_cti_s) > 1e-9
                        or grade.available_cti_s < grade.required_cti_s
                    ):
                        raise DomainError(
                            code="PROTECTION_ZONE_TIME_GRADING_EVIDENCE_MISMATCH",
                            message="Persisted inverse-time grading must exactly match a coordinated, evaluable Protection Study grade and its required/available CTI.",
                            details={"zone_id": zone.zone_id, "scenario_id": relationship.scenario_id,
                                     "evidence_id": relationship.evidence_id,
                                     "expected_evidence_id": expected_evidence_id,
                                     "study_grade_status": grade.status,
                                     "study_available_cti_s": grade.available_cti_s,
                                     "persisted_available_cti_s": relationship.evaluated_cti_s,
                                     "study_required_cti_s": grade.required_cti_s,
                                     "persisted_required_cti_s": relationship.required_cti_s},
                        )

                time_grade_pairs = {
                    (item.primary_element_id, item.backup_element_id)
                    for item in zone.time_grading
                }
                if inverse_time_members:
                    covered_time_members = {
                        element_id
                        for primary, backup in time_grade_pairs
                        for element_id in (primary, backup)
                    }
                    expected_time_keys = {
                        (primary, backup, scenario.scenario_id)
                        for primary, backup in time_grade_pairs
                        for scenario in study.fault_scenarios
                    }
                    if covered_time_members != inverse_time_members or time_grade_keys != expected_time_keys:
                        raise DomainError(
                            code="PROTECTION_ZONE_TIME_GRADING_COVERAGE_INVALID",
                            message="Every ANSI 51/51N zone member must participate in an explicit primary/backup relationship, with one authoritative CTI grade for every current Protection Study fault scenario.",
                            details={"zone_id": zone.zone_id,
                                     "inverse_time_member_ids": tuple(sorted(inverse_time_members)),
                                     "covered_member_ids": tuple(sorted(covered_time_members)),
                                     "expected_pair_scenario_keys": tuple(sorted(expected_time_keys)),
                                     "actual_pair_scenario_keys": tuple(sorted(time_grade_keys))},
                        )

                # ANSI 67 is an instantaneous directional element in this
                # contract. Do not pretend the 51/51N inverse-time CTI grader
                # produced a time margin for two ANSI 67 functions.
                for relationship in zone.directional_grading:
                    if relationship.minimum_margin_s != 0.0 or relationship.evaluated_margin_s != 0.0:
                        raise DomainError(
                            code="PROTECTION_ZONE_DIRECTIONAL_TIME_MARGIN_UNSUPPORTED",
                            message="ANSI 67 directional selectivity is validated from actual phasor decisions; inverse-time CTI margins are not attributed to instantaneous ANSI 67 elements.",
                            details={"zone_id": zone.zone_id, "primary_element_id": relationship.primary_element_id,
                                     "backup_element_id": relationship.backup_element_id,
                                     "scenario_id": relationship.scenario_id},
                        )

                # Require actual ANSI 67 operating decisions, not merely
                # authored forward/reverse grading relationships. Each primary
                # and backup function must have one valid scenario-bound decision
                # with its own CT/PT-CVT phasors, polarity/reference basis and
                # measured directional comparator result.
                scenarios_by_id = {scenario.scenario_id: scenario for scenario in study.fault_scenarios}
                operating_by_element_scenario: dict[tuple[str, str], list[Any]] = {}
                for item in zone.directional_operating_evidence:
                    operating_by_element_scenario.setdefault((item.element_id, item.scenario_id), []).append(item)
                expected_operating_keys = {
                    (element_id, relationship.scenario_id)
                    for relationship in zone.directional_grading
                    for element_id in (relationship.primary_element_id, relationship.backup_element_id)
                }
                if set(operating_by_element_scenario) != expected_operating_keys or any(
                    len(items) != 1 for items in operating_by_element_scenario.values()
                ):
                    raise DomainError(
                        code="PROTECTION_ZONE_DIRECTIONAL_OPERATING_COVERAGE_INVALID",
                        message="Every primary and backup ANSI 67 function requires exactly one actual operating/polarization evidence record for each graded fault scenario.",
                        details={"zone_id": zone.zone_id,
                                 "expected_element_scenario_keys": tuple(sorted(expected_operating_keys)),
                                 "actual_element_scenario_keys": tuple(sorted(operating_by_element_scenario))},
                    )
                for relationship in zone.directional_grading:
                    scenario_result = scenarios_by_id.get(relationship.scenario_id)
                    if scenario_result is None or not scenario_result.relay_evaluation_completed:
                        raise DomainError(
                            code="PROTECTION_ZONE_DIRECTIONAL_SCENARIO_NOT_EVALUATED",
                            message="ANSI 67 evidence requires a completed relay evaluation for the exact fault scenario.",
                            details={"zone_id": zone.zone_id, "scenario_id": relationship.scenario_id},
                        )
                    for element_id in (relationship.primary_element_id, relationship.backup_element_id):
                        matching_decisions = tuple(
                            decision for decision in scenario_result.execution.decisions
                            if str(decision.element_id) == element_id
                            and str(decision.function_code).strip().upper() == "67"
                        )
                        if len(matching_decisions) != 1:
                            raise DomainError(
                                code="PROTECTION_ZONE_DIRECTIONAL_DECISION_MISSING",
                                message="Each graded ANSI 67 element must have exactly one actual Protection Study decision in its scenario.",
                                details={"zone_id": zone.zone_id, "element_id": element_id,
                                         "scenario_id": relationship.scenario_id,
                                         "matching_decisions": len(matching_decisions)},
                            )
                        try:
                            recomputed_operating = ProtectionZoneDirectionalOperatingEvidence.from_decision(
                                decision=matching_decisions[0],
                                study_id=str(study.study_id),
                                project_id=active.project_id,
                                activation_generation=int(study.activation_generation),
                                scenario_id=relationship.scenario_id,
                                topology_revision=current_revision,
                            )
                        except (KeyError, TypeError, ValueError) as exc:
                            raise DomainError(
                                code="PROTECTION_ZONE_DIRECTIONAL_OPERATING_EVIDENCE_INVALID",
                                message="ANSI 67 decision lacks valid scenario-bound phasor, polarity, channel or directional operating evidence.",
                                details={"zone_id": zone.zone_id, "element_id": element_id,
                                         "scenario_id": relationship.scenario_id, "reason": str(exc)},
                            ) from exc
                        persisted = operating_by_element_scenario[(element_id, relationship.scenario_id)][0]
                        if recomputed_operating != persisted or recomputed_operating.direction != relationship.direction:
                            raise DomainError(
                                code="PROTECTION_ZONE_DIRECTIONAL_OPERATING_EVIDENCE_TAMPERED",
                                message="Persisted ANSI 67 operating/polarization evidence does not match the actual Study decision and authored grading direction.",
                                details={"zone_id": zone.zone_id, "element_id": element_id,
                                         "scenario_id": relationship.scenario_id,
                                         "actual_direction": recomputed_operating.direction,
                                         "graded_direction": relationship.direction},
                            )

                # Compare study evidence with the live Breaker rating and the
                # current topology. The evidence record uses symmetrical RMS kA;
                # it is not interchangeable with peak/asymmetrical duty.
                duty_by_breaker_scenario: dict[tuple[str, str], list[Any]] = {}
                for item in zone.breaker_duty_evidence:
                    duty_by_breaker_scenario.setdefault((item.breaker_id, item.scenario_id), []).append(item)
                expected_duty_keys = {
                    (breaker_id, scenario.scenario_id)
                    for breaker_id in zone.trip_target_ids
                    for scenario in study.fault_scenarios
                }
                if set(duty_by_breaker_scenario) != expected_duty_keys or any(
                    len(items) != 1 for items in duty_by_breaker_scenario.values()
                ):
                    raise DomainError(
                        code="PROTECTION_ZONE_BREAKER_DUTY_COVERAGE_INVALID",
                        message="Every trip breaker requires exactly one study-derived duty record for every current fault scenario.",
                        details={"zone_id": zone.zone_id,
                                 "expected_breaker_scenario_keys": tuple(sorted(expected_duty_keys)),
                                 "actual_breaker_scenario_keys": tuple(sorted(duty_by_breaker_scenario))},
                    )
                scenarios_by_id = {scenario.scenario_id: scenario for scenario in study.fault_scenarios}
                for (breaker_id, scenario_id), records in duty_by_breaker_scenario.items():
                    evidence = records[0]
                    breaker = network.get_by_identity(breaker_id)
                    live_rating = getattr(breaker, "interrupting_ka", None)
                    live_voltage = getattr(breaker, "voltage_kv", None)
                    if (
                        breaker is None
                        or getattr(breaker, "element_type", "").casefold() != "breaker"
                        or live_rating is None
                        or live_voltage is None
                        or not isfinite(float(live_rating))
                        or not isfinite(float(live_voltage))
                        or evidence.topology_revision != current_revision
                        or evidence.study_id != str(study.study_id)
                        or evidence.project_id != active.project_id
                        or evidence.activation_generation != study.activation_generation
                        or evidence.scenario_id != scenario_id
                        or not evidence.study_derived
                        or abs(float(live_rating) - evidence.interrupting_rating_ka_rms) > 1e-9
                        or abs(float(live_voltage) - evidence.voltage_kv) > 1e-6
                    ):
                        raise DomainError(
                            code="PROTECTION_ZONE_BREAKER_DUTY_EVIDENCE_INVALID",
                            message="Breaker duty must be study-derived from exact terminal conductor identities and match the live breaker rating and voltage.",
                            details={"zone_id": zone.zone_id, "breaker_id": breaker_id,
                                     "scenario_id": scenario_id, "evidence_id": evidence.evidence_id,
                                     "live_interrupting_ka": live_rating, "live_voltage_kv": live_voltage},
                        )
                    try:
                        recomputed = type(evidence).from_fault_scenario(
                            breaker_id=breaker_id,
                            terminal_role=evidence.terminal_role,
                            conductor_ids=evidence.conductor_ids,
                            study_result=study,
                            scenario=scenarios_by_id[scenario_id],
                            interrupting_rating_ka_rms=float(live_rating),
                            voltage_kv=float(live_voltage),
                        )
                    except (KeyError, TypeError, ValueError) as exc:
                        raise DomainError(
                            code="PROTECTION_ZONE_BREAKER_DUTY_SOURCE_INVALID",
                            message="Authoritative short-circuit conductor evidence is missing, ambiguous or inconsistent for this breaker terminal.",
                            details={"zone_id": zone.zone_id, "breaker_id": breaker_id,
                                     "scenario_id": scenario_id, "reason": str(exc)},
                        ) from exc
                    if recomputed != evidence:
                        raise DomainError(
                            code="PROTECTION_ZONE_BREAKER_DUTY_EVIDENCE_TAMPERED",
                            message="Persisted breaker duty does not exactly match the current authoritative short-circuit conductor records.",
                            details={"zone_id": zone.zone_id, "breaker_id": breaker_id,
                                     "scenario_id": scenario_id, "evidence_id": evidence.evidence_id},
                        )

                for binding in bindings:
                    binding_component = self._protection_zone_binding_component(
                        resolver, binding
                    )
                    if not binding_component.intersection(protected_endpoints):
                        raise DomainError(
                            code="PROTECTION_ZONE_MEASUREMENT_OUTSIDE_BOUNDARY",
                            message="A commissioned CT measurement boundary is not electrically connected to the declared protected object.",
                            details={
                                "zone_id": zone.zone_id,
                                "binding_id": binding.binding_id,
                                "protection_element_id": binding.protection_element_id,
                                "protected_object_id": zone.protected_object_id,
                            },
                        )
                for breaker_id in zone.trip_target_ids:
                    breaker = network.get_by_identity(breaker_id)
                    breaker_components = self._protection_zone_equipment_components(
                        resolver, breaker
                    )
                    if not any(
                        component.intersection(protected_endpoints)
                        for component in breaker_components
                    ):
                        raise DomainError(
                            code="PROTECTION_ZONE_TRIP_PATH_UNREACHABLE",
                            message="A declared breaker trip target has no explicit electrical terminal path to the protected object's topology component.",
                            details={
                                "zone_id": zone.zone_id,
                                "breaker_id": breaker_id,
                                "protected_object_id": zone.protected_object_id,
                            },
                        )
            except DomainError:
                raise
            except (TypeError, ValueError, KeyError, AttributeError, RuntimeError) as exc:
                raise DomainError(
                    code="PROTECTION_ZONE_TOPOLOGY_RESOLUTION_FAILED",
                    message="Protection zone endpoint reachability could not be proven from the authoritative Core topology.",
                    details={"zone_id": zone.zone_id, "reason": str(exc)},
                ) from exc

    @staticmethod
    def _protection_zone_result(
        zone: ProtectionZoneConfiguration, message: str
    ) -> ApplicationResult[ProtectionZoneConfiguration]:
        return ApplicationResult.success_result(
            value=zone,
            message=message,
            metadata={
                "object_type": "protection_zone",
                "object_id": zone.zone_id,
                "zone_id": zone.zone_id,
                "protected_object_type": zone.protected_object_type,
                "protected_object_id": zone.protected_object_id,
                "relay_ids": zone.relay_ids,
                "trip_target_ids": zone.trip_target_ids,
            },
        )

    def prepare_protection_zone_commissioning(
        self, zone: ProtectionZoneConfiguration
    ) -> ProtectionZoneConfiguration:
        """Build a detached commissioning candidate from the active Study and Core evidence.

        This method does not mutate project configuration. The caller must submit
        the returned candidate through UpdateProtectionZoneCommand; the normal
        transactional service path recomputes and revalidates every evidence item.
        """
        if not isinstance(zone, ProtectionZoneConfiguration):
            raise TypeError("zone must be ProtectionZoneConfiguration.")
        active = self._require_configuration()
        if zone.project_id != active.project_id:
            raise DomainError(
                code="PROTECTION_ZONE_PROJECT_MISMATCH",
                message="Protection zone commissioning candidate belongs to another project.",
                details={"zone_id": zone.zone_id, "zone_project_id": zone.project_id, "active_project_id": active.project_id},
            )
        if zone.enabled or zone.commissioned:
            raise DomainError(
                code="PROTECTION_ZONE_ALREADY_COMMISSIONED",
                message="Only a disabled, uncommissioned Protection Zone can be prepared for commissioning.",
                details={"zone_id": zone.zone_id},
            )
        if zone.feeder_root_endpoint is None or not zone.expected_ct_sequence_ids or not zone.directional_grading or not zone.measurement_binding_ids or not zone.trip_target_ids:
            raise DomainError(
                code="PROTECTION_ZONE_COMMISSIONING_INPUT_INCOMPLETE",
                message="Commissioning preparation requires an exact feeder root, ordered CT sequence, directional grading, measurement bindings and Breaker trip targets.",
                details={"zone_id": zone.zone_id},
            )
        if self._protection_study_result_provider is None:
            raise DomainError(
                code="PROTECTION_ZONE_STUDY_EVIDENCE_UNAVAILABLE",
                message="Commissioning requires the active-project Protection Study result provider.",
                details={"zone_id": zone.zone_id},
            )
        study = self._protection_study_result_provider(active.project_id)
        network = self._network_provider() if self._network_provider is not None else None
        if (
            study is None or network is None
            or getattr(study, "project_id", None) != active.project_id
            or getattr(study, "topology_revision", None) != getattr(network, "topology_revision", None)
            or zone.topology_revision != getattr(network, "topology_revision", None)
            or not bool(getattr(network, "topology_valid", False))
            or bool(getattr(network, "topology_dirty", True))
            or getattr(study, "measurement_snapshot_evaluated", True)
            or not getattr(study, "fault_scenarios", ())
        ):
            raise DomainError(
                code="PROTECTION_ZONE_STUDY_EVIDENCE_STALE",
                message="A current project-matched Protection Study with completed fault scenarios is required.",
                details={"zone_id": zone.zone_id, "project_id": active.project_id},
            )
        scenarios_by_id = {item.scenario_id: item for item in study.fault_scenarios}
        operating: dict[tuple[str, str], ProtectionZoneDirectionalOperatingEvidence] = {}
        for relationship in zone.directional_grading:
            scenario = scenarios_by_id.get(relationship.scenario_id)
            if scenario is None or not scenario.relay_evaluation_completed:
                raise DomainError(
                    code="PROTECTION_ZONE_DIRECTIONAL_SCENARIO_NOT_EVALUATED",
                    message="The selected grading scenario has no completed relay evaluation.",
                    details={"zone_id": zone.zone_id, "scenario_id": relationship.scenario_id},
                )
            for element_id in (relationship.primary_element_id, relationship.backup_element_id):
                decisions = tuple(
                    decision for decision in scenario.execution.decisions
                    if str(decision.element_id) == element_id
                    and str(decision.function_code).strip().upper() == "67"
                )
                if len(decisions) != 1:
                    raise DomainError(
                        code="PROTECTION_ZONE_DIRECTIONAL_DECISION_MISSING",
                        message="Exactly one actual ANSI 67 decision is required for each graded element/scenario.",
                        details={"zone_id": zone.zone_id, "element_id": element_id,
                                 "scenario_id": relationship.scenario_id, "decision_count": len(decisions)},
                    )
                try:
                    evidence = ProtectionZoneDirectionalOperatingEvidence.from_decision(
                        decision=decisions[0], study_id=str(study.study_id),
                        project_id=active.project_id,
                        activation_generation=int(study.activation_generation),
                        scenario_id=relationship.scenario_id,
                        topology_revision=study.topology_revision,
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    raise DomainError(
                        code="PROTECTION_ZONE_DIRECTIONAL_OPERATING_EVIDENCE_INVALID",
                        message="Actual ANSI 67 operating/polarization evidence is incomplete or invalid.",
                        details={"zone_id": zone.zone_id, "element_id": element_id,
                                 "scenario_id": relationship.scenario_id, "reason": str(exc)},
                    ) from exc
                if evidence.direction != relationship.direction:
                    raise DomainError(
                        code="PROTECTION_ZONE_DIRECTIONAL_DIRECTION_MISMATCH",
                        message="Measured ANSI 67 direction does not match the authored grading relationship.",
                        details={"zone_id": zone.zone_id, "element_id": element_id,
                                 "scenario_id": relationship.scenario_id,
                                 "measured_direction": evidence.direction,
                                 "graded_direction": relationship.direction},
                    )
                operating[(element_id, relationship.scenario_id)] = evidence

        duty_records: list[Any] = []
        for breaker_id in zone.trip_target_ids:
            breaker = network.get_by_identity(breaker_id)
            rating = getattr(breaker, "interrupting_ka", None)
            voltage = getattr(breaker, "voltage_kv", None)
            if breaker is None or rating is None or voltage is None:
                raise DomainError(
                    code="PROTECTION_ZONE_BREAKER_RATING_UNAVAILABLE",
                    message="Every trip target requires live Breaker interrupting and voltage ratings.",
                    details={"zone_id": zone.zone_id, "breaker_id": breaker_id},
                )
            for scenario in study.fault_scenarios:
                result = scenario.short_circuit_result
                records = tuple(getattr(result, "conductor_currents", {}).values())
                phase_records: dict[str, list[Any]] = {"A": [], "B": [], "C": []}
                for record in records:
                    if (
                        record.equipment_id == breaker_id
                        and record.equipment_type.casefold() == "breaker"
                        and record.terminal_role == "FROM"
                        and record.phase_or_sequence in phase_records
                    ):
                        phase_records[record.phase_or_sequence].append(record)
                if any(len(phase_records[phase]) != 1 for phase in ("A", "B", "C")):
                    raise DomainError(
                        code="PROTECTION_ZONE_BREAKER_TERMINAL_CURRENT_MISSING",
                        message="The Study must emit exactly one exact FROM-terminal conductor current for each Breaker phase.",
                        details={"zone_id": zone.zone_id, "breaker_id": breaker_id,
                                 "scenario_id": scenario.scenario_id,
                                 "phase_counts": {phase: len(items) for phase, items in phase_records.items()}},
                    )
                conductor_ids = {phase: phase_records[phase][0].conductor_id for phase in ("A", "B", "C")}
                try:
                    duty_records.append(BreakerInterruptingDutyEvidence.from_fault_scenario(
                        breaker_id=breaker_id, terminal_role="FROM", conductor_ids=conductor_ids,
                        study_result=study, scenario=scenario,
                        interrupting_rating_ka_rms=float(rating), voltage_kv=float(voltage),
                    ))
                except (KeyError, TypeError, ValueError) as exc:
                    raise DomainError(
                        code="PROTECTION_ZONE_BREAKER_DUTY_SOURCE_INVALID",
                        message="Exact Breaker terminal conductor evidence cannot establish interrupting duty.",
                        details={"zone_id": zone.zone_id, "breaker_id": breaker_id,
                                 "scenario_id": scenario.scenario_id, "reason": str(exc)},
                    ) from exc
        return replace(
            zone,
            directional_operating_evidence=tuple(operating[key] for key in sorted(operating)),
            breaker_duty_evidence=tuple(duty_records),
            enabled=False,
            commissioned=True,
        )

    def create_protection_zone(
        self, *, zone: ProtectionZoneConfiguration, transaction: Transaction
    ) -> ApplicationResult[ProtectionZoneConfiguration]:
        self._require_transaction(transaction)
        if not isinstance(zone, ProtectionZoneConfiguration):
            raise TypeError("zone must be ProtectionZoneConfiguration.")
        active = self._require_configuration()
        try:
            active.get_zone(zone.zone_id)
        except KeyError:
            pass
        else:
            raise ResourceError(
                code="PROTECTION_ZONE_ALREADY_EXISTS",
                message=f"Protection zone already exists: {zone.zone_id}",
                details={"zone_id": zone.zone_id},
            )
        self._validate_protection_zone_target(zone)
        try:
            active.add_zone(zone)
        except (KeyError, TypeError, ValueError) as exc:
            raise DomainError(
                code="PROTECTION_ZONE_MEMBERSHIP_INVALID",
                message=f"Protection zone membership is invalid: {exc}",
                details={"zone_id": zone.zone_id},
            ) from exc
        transaction.record_undo(lambda: active.remove_zone(zone.zone_id))
        return self._protection_zone_result(
            zone, f"Protection zone created: {zone.zone_id}"
        )

    def update_protection_zone(
        self, *, zone: ProtectionZoneConfiguration, transaction: Transaction
    ) -> ApplicationResult[ProtectionZoneConfiguration]:
        self._require_transaction(transaction)
        if not isinstance(zone, ProtectionZoneConfiguration):
            raise TypeError("zone must be ProtectionZoneConfiguration.")
        active = self._require_configuration()
        try:
            previous = active.get_zone(zone.zone_id)
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_ZONE_NOT_FOUND",
                message=f"Protection zone not found: {zone.zone_id}",
                details={"zone_id": zone.zone_id},
            ) from exc
        self._validate_protection_zone_target(zone)
        try:
            active.replace_zone(zone)
        except (KeyError, TypeError, ValueError) as exc:
            raise DomainError(
                code="PROTECTION_ZONE_MEMBERSHIP_INVALID",
                message=f"Protection zone membership is invalid: {exc}",
                details={"zone_id": zone.zone_id},
            ) from exc
        transaction.record_undo(lambda previous=previous: active.replace_zone(previous))
        return self._protection_zone_result(
            zone, f"Protection zone updated: {zone.zone_id}"
        )

    def delete_protection_zone(
        self, *, zone_id: str, transaction: Transaction
    ) -> ApplicationResult[ProtectionZoneConfiguration]:
        self._require_transaction(transaction)
        if not isinstance(zone_id, str) or not zone_id.strip():
            raise ValueError("zone_id must be a non-empty string.")
        active = self._require_configuration()
        try:
            previous = active.remove_zone(zone_id.strip())
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_ZONE_NOT_FOUND",
                message=f"Protection zone not found: {zone_id}",
                details={"zone_id": zone_id},
            ) from exc
        transaction.record_undo(lambda: active.add_zone(previous))
        return self._protection_zone_result(
            previous, f"Protection zone deleted: {previous.zone_id}"
        )

    def create_differential_scheme(
        self,
        *,
        scheme: DifferentialProtectionSchemeConfiguration,
        transaction: Transaction,
    ) -> ApplicationResult[DifferentialProtectionSchemeConfiguration]:
        """Persist explicit CT measurement membership for a differential scheme."""
        self._require_transaction(transaction)
        if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
            raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
        active = self._require_configuration()
        self._validate_differential_scheme_ownership(active, scheme)
        network = self._network_provider() if self._network_provider is not None else None
        if network is not None:
            try:
                protected_object = network.get_by_id(scheme.protected_object_type, scheme.protected_object_id)
            except (KeyError, LookupError) as exc:
                raise ResourceError(
                    code="PROTECTION_DIFFERENTIAL_TARGET_NOT_FOUND",
                    message="Differential scheme protected object is not present in the active Core Network.",
                    details={"object_type": scheme.protected_object_type, "object_id": scheme.protected_object_id},
                ) from exc
            actual_type = str(getattr(protected_object, "TYPE", scheme.protected_object_type)).strip().lower()
            expected_type = scheme.protected_object_type
            if actual_type != expected_type:
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_TARGET_TYPE_MISMATCH",
                    message="Differential scheme protected-object type does not match the authoritative Core object.",
                    details={"expected_type": expected_type, "actual_type": actual_type, "object_id": scheme.protected_object_id},
                )
        active.add_differential_scheme(scheme)
        transaction.record_undo(lambda: active.remove_differential_scheme(scheme.scheme_id))
        return ApplicationResult.success_result(
            value=scheme,
            message=f"Differential protection scheme created: {scheme.scheme_id}",
            metadata={
                "object_type": "differential_protection_scheme",
                "object_id": scheme.scheme_id,
                "protection_element_id": scheme.protection_element_id,
                "protected_object_type": scheme.protected_object_type,
                "protected_object_id": scheme.protected_object_id,
                "measurement_binding_ids": scheme.measurement_binding_ids,
            },
        )

    def update_differential_scheme(
        self,
        *,
        scheme: DifferentialProtectionSchemeConfiguration,
        transaction: Transaction,
    ) -> ApplicationResult[DifferentialProtectionSchemeConfiguration]:
        """Replace one differential scheme transactionally without changing its CT bindings."""
        self._require_transaction(transaction)
        if not isinstance(scheme, DifferentialProtectionSchemeConfiguration):
            raise TypeError("scheme must be DifferentialProtectionSchemeConfiguration.")
        active = self._require_configuration()
        self._validate_differential_scheme_ownership(active, scheme)
        try:
            previous = active.get_differential_scheme(scheme.scheme_id)
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_DIFFERENTIAL_SCHEME_NOT_FOUND",
                message=f"Differential protection scheme not found: {scheme.scheme_id}",
                details={"scheme_id": scheme.scheme_id},
            ) from exc
        network = self._network_provider() if self._network_provider is not None else None
        if network is not None:
            try:
                protected_object = network.get_by_id(scheme.protected_object_type, scheme.protected_object_id)
            except (KeyError, LookupError) as exc:
                raise ResourceError(
                    code="PROTECTION_DIFFERENTIAL_TARGET_NOT_FOUND",
                    message="Differential scheme protected object is not present in the active Core Network.",
                    details={"object_type": scheme.protected_object_type, "object_id": scheme.protected_object_id},
                ) from exc
            actual_type = str(getattr(protected_object, "TYPE", scheme.protected_object_type)).strip().lower()
            if actual_type != scheme.protected_object_type:
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_TARGET_TYPE_MISMATCH",
                    message="Differential scheme protected-object type does not match the authoritative Core object.",
                    details={"expected_type": scheme.protected_object_type, "actual_type": actual_type, "object_id": scheme.protected_object_id},
                )
        active.replace_differential_scheme(scheme)
        transaction.record_undo(lambda previous=previous: active.replace_differential_scheme(previous))
        return ApplicationResult.success_result(
            value=scheme,
            message=f"Differential protection scheme updated: {scheme.scheme_id}",
            metadata={
                "object_type": "differential_protection_scheme",
                "object_id": scheme.scheme_id,
                "protection_element_id": scheme.protection_element_id,
            },
        )

    def evaluate_differential_scheme(
        self, *, scheme_id: str, samples: Mapping[str, DifferentialCurrentSample]
    ) -> DifferentialProtectionEvaluationReport:
        """Evaluate ANSI 87 from a coherent, explicitly commissioned CT sample set.

        The method is read-only: it produces an engineering report and never
        operates a breaker or writes relay/output state.
        """
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        if not isinstance(samples, Mapping):
            raise TypeError("samples must be keyed by explicit differential measurement binding ID.")
        active = self._require_configuration()
        try:
            scheme = active.get_differential_scheme(scheme_id.strip())
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_DIFFERENTIAL_SCHEME_NOT_FOUND",
                message=f"Differential protection scheme not found: {scheme_id}",
                details={"scheme_id": scheme_id},
            ) from exc
        self._validate_differential_scheme_ownership(active, scheme)
        network = self._network_provider() if self._network_provider is not None else None
        channels = self._measurement_channel_provider() if self._measurement_channel_provider is not None else None
        if network is None or channels is None:
            raise DomainError(
                code="PROTECTION_DIFFERENTIAL_CONTEXT_UNAVAILABLE",
                message="ANSI 87 evaluation requires the active Core Network and authoritative MeasurementChannel registry.",
                details={"scheme_id": scheme.scheme_id},
            )
        if scheme.protected_object_type == "transformer":
            raise DomainError(
                code="PROTECTION_DIFFERENTIAL_TRANSFORMER_COMPENSATION_UNSUPPORTED",
                message=(
                    "Transformer ANSI 87 evaluation is blocked until an equipment-specific "
                    "winding/CT association and vector-group/phase compensation contract is available."
                ),
                details={
                    "scheme_id": scheme.scheme_id,
                    "protected_object_type": scheme.protected_object_type,
                    "protected_object_id": scheme.protected_object_id,
                    "evaluation_status": "BLOCKED_UNSUPPORTED_TRANSFORMER_COMPENSATION",
                },
            )
        topology_diagnostics = self.validate_measurement_binding_associations(network)
        if topology_diagnostics:
            raise DomainError(
                code="PROTECTION_DIFFERENTIAL_CT_TOPOLOGY_INVALID",
                message="ANSI 87 CT primary-side topology associations require explicit reconciliation.",
                details={"scheme_id": scheme.scheme_id, "diagnostics": topology_diagnostics},
            )
        scenario_ids = set()
        topology_revisions = set()
        sample_timestamps = set()
        instrument_ids = []
        channel_ids = []
        for binding_id in scheme.measurement_binding_ids:
            binding = active.get_measurement_binding(binding_id)
            sample = samples.get(binding_id)
            if not isinstance(sample, DifferentialCurrentSample):
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_SAMPLE_MISSING",
                    message="Every configured CT member requires a typed differential sample.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id},
                )
            if binding.measurement_type.strip().lower() != "current":
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_MEMBER_NOT_CURRENT",
                    message="ANSI 87 members must be current bindings.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id},
                )
            try:
                instrument = network.get_by_identity(binding.instrument_id)
            except (KeyError, ValueError) as exc:
                raise ResourceError(
                    code="PROTECTION_DIFFERENTIAL_CT_NOT_FOUND",
                    message=f"Differential CT not found: {binding.instrument_id}",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id},
                ) from exc
            if not isinstance(instrument, CurrentTransformer):
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_INSTRUMENT_NOT_CT",
                    message="ANSI 87 member binding must reference an authoritative CurrentTransformer.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id,
                             "instrument_id": binding.instrument_id, "actual_type": type(instrument).__name__},
                )
            channel = channels.get(binding.channel_id)
            if channel is None:
                raise ResourceError(
                    code="PROTECTION_DIFFERENTIAL_CHANNEL_NOT_FOUND",
                    message=f"Differential MeasurementChannel not found: {binding.channel_id}",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id,
                             "channel_id": binding.channel_id},
                )
            if (
                channel.source_id != binding.instrument_id
                or channel.signal_type is not MeasurementSignalType.CURRENT
                or channel.phase is not MeasurementPhase.THREE_PHASE
                or channel.unit != "A"
                or not channel.available
                or channel.quality is not MeasurementQuality.GOOD
            ):
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_CHANNEL_CONTRACT_INVALID",
                    message="ANSI 87 channel must be the bound CT's three-phase current channel in amperes.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id,
                             "channel_id": binding.channel_id, "source_id": channel.source_id,
                             "signal_type": str(channel.signal_type), "phase": str(channel.phase),
                             "unit": channel.unit},
                )
            commissioning = binding.commissioning_record
            if commissioning is None or commissioning.instrument_type != "CT":
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_CT_NOT_COMMISSIONED",
                    message="ANSI 87 requires explicit CT commissioning evidence for every scheme member.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id,
                             "instrument_id": binding.instrument_id},
                )
            commissioning_diagnostics = commissioning.validate_binding(binding, channel)
            if commissioning_diagnostics:
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_CT_COMMISSIONING_INVALID",
                    message="ANSI 87 CT commissioning evidence does not match the live binding/channel.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id,
                             "diagnostics": commissioning_diagnostics},
                )
            if (
                sample.instrument_id != binding.instrument_id
                or sample.channel_id != binding.channel_id
                or sample.primary_current_normalized is not True
                or sample.reference_basis_id != "PRIMARY_AMPS"
                or sample.quality != "GOOD"
                or sample.scenario_id is None
                or sample.topology_revision is None
                or sample.sample_timestamp is None
            ):
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_SAMPLE_PROVENANCE_INVALID",
                    message="ANSI 87 sample requires exact instrument/channel identity, GOOD quality, coherent time/topology and verified primary-amp normalization.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id,
                             "reference_basis_id": sample.reference_basis_id,
                             "instrument_id": sample.instrument_id, "channel_id": sample.channel_id,
                             "quality": sample.quality, "primary_current_normalized": sample.primary_current_normalized},
                )
            scenario_ids.add(sample.scenario_id)
            topology_revisions.add(sample.topology_revision)
            sample_timestamps.add(sample.sample_timestamp)
            instrument_ids.append(binding.instrument_id)
            channel_ids.append(binding.channel_id)
        if len(scenario_ids) != 1 or len(topology_revisions) != 1 or len(sample_timestamps) != 1:
            raise DomainError(
                code="PROTECTION_DIFFERENTIAL_SAMPLE_COHERENCE_INVALID",
                message="ANSI 87 CT samples must share one scenario, topology revision and sample timestamp.",
                details={"scheme_id": scheme.scheme_id, "scenario_ids": sorted(scenario_ids),
                         "topology_revisions": sorted(topology_revisions),
                         "sample_timestamps": sorted(sample_timestamps)},
            )
        result = evaluate_differential_scheme(scheme, samples=samples)
        return DifferentialProtectionEvaluationReport(
            scheme_id=scheme.scheme_id,
            protection_element_id=scheme.protection_element_id,
            protected_object_type=scheme.protected_object_type,
            protected_object_id=scheme.protected_object_id,
            scenario_id=next(iter(scenario_ids)),
            topology_revision=next(iter(topology_revisions)),
            sample_timestamp=next(iter(sample_timestamps)),
            input_binding_ids=scheme.measurement_binding_ids,
            instrument_ids=tuple(instrument_ids),
            channel_ids=tuple(channel_ids),
            result=result,
        )

    def delete_differential_scheme(
        self,
        *,
        scheme_id: str,
        transaction: Transaction,
    ) -> ApplicationResult[DifferentialProtectionSchemeConfiguration]:
        """Remove one differential scheme without altering its CT bindings."""
        self._require_transaction(transaction)
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        active = self._require_configuration()
        try:
            scheme = active.remove_differential_scheme(scheme_id.strip())
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_DIFFERENTIAL_SCHEME_NOT_FOUND",
                message=f"Differential protection scheme not found: {scheme_id}",
                details={"scheme_id": scheme_id},
            ) from exc
        transaction.record_undo(lambda: active.add_differential_scheme(scheme))
        return ApplicationResult.success_result(
            value=scheme,
            message=f"Differential protection scheme removed: {scheme.scheme_id}",
            metadata={"object_type": "differential_protection_scheme", "object_id": scheme.scheme_id},
        )

    def delete_measurement_binding(
        self,
        *,
        binding_id: str,
        transaction: Transaction,
    ) -> ApplicationResult[ProtectionMeasurementBinding]:
        """Remove one source binding transactionally without changing channels."""
        self._require_transaction(transaction)
        if not isinstance(binding_id, str) or not binding_id.strip():
            raise ValueError("binding_id must be a non-empty string.")
        active = self._require_configuration()
        binding = active.remove_measurement_binding(binding_id.strip())
        transaction.record_undo(lambda: active.add_measurement_binding(binding))
        return ApplicationResult.success_result(
            value=binding,
            message=f"Protection source binding removed: {binding.binding_id}",
            metadata={
                "object_type": "protection_measurement_binding",
                "object_id": binding.binding_id,
                "element_id": binding.protection_element_id,
                "input_name": binding.relay_input_id,
            },
        )

    def delete_configuration(self, *, element_id: str, transaction: Transaction) -> ApplicationResult[ProtectionFunctionConfiguration]:
        self._require_transaction(transaction)
        if not isinstance(element_id, str) or not element_id.strip(): raise ValueError("element_id must be a non-empty string.")
        active = self._require_configuration()
        try: previous = active.remove(element_id.strip())
        except KeyError as exc: raise ResourceError(code="PROTECTION_CONFIGURATION_NOT_FOUND", message=f"Protection configuration not found: {element_id}", details={"element_id": element_id}) from exc
        transaction.record_undo(lambda previous=previous: active.add(previous)); return self._success(previous, f"Protection configuration deleted: {element_id}")

    @staticmethod
    def _require_transaction(transaction: Transaction) -> None:
        if not isinstance(transaction, Transaction): raise TypeError("transaction must be a Transaction.")
        if not transaction.active: raise RuntimeError("Transaction must be active.")

    def _success(
        self,
        value: ProtectionFunctionConfiguration,
        message: str,
        *,
        affected_relay_ids: tuple[str, ...] = (),
    ) -> ApplicationResult[ProtectionFunctionConfiguration]:
        relay_ids = tuple(dict.fromkeys(
            str(relay_id)
            for relay_id in (affected_relay_ids or (value.relay_id,))
            if relay_id is not None and str(relay_id)
        ))
        return ApplicationResult.success_result(
            value=value,
            message=message,
            metadata={
                "object_type": "protection_configuration",
                "object_id": value.element_id,
                "element_id": value.element_id,
                "relay_id": str(value.relay_id),
                "affected_relay_ids": relay_ids,
            },
        )


__all__ = ["ProtectionConfigurationService"]
