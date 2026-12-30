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
from core.model.transformer import Transformer
from core.protection.transformer_differential_association import resolve_transformer_differential_ct_associations
from core.application.synchronism_check import SynchronismCheckProjectConfiguration
from core.protection.project_configuration import (
    ProtectionFunctionConfiguration,
    DifferentialProtectionSchemeConfiguration,
    ProtectionZoneConfiguration,
    ProtectionProjectConfiguration,
)


class ProtectionConfigurationService:
    """Own mutable project association state without owning physical equipment."""

    def __init__(self, configuration: ProtectionProjectConfiguration, network_provider: Callable[[], Network | None] | None = None, measurement_channel_provider: Callable[[], Mapping[str, MeasurementChannel]] | None = None) -> None:
        self._configuration: ProtectionProjectConfiguration | None = None
        if network_provider is not None and not callable(network_provider): raise TypeError("network_provider must be callable.")
        if measurement_channel_provider is not None and not callable(measurement_channel_provider): raise TypeError("measurement_channel_provider must be callable.")
        self._network_provider = network_provider
        self._measurement_channel_provider = measurement_channel_provider; self.activate(configuration)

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
        if active_channels is not None and code == "64REF":
            expected_inputs = {
                "phase_residual_current": MeasurementPhase.ZERO_SEQUENCE,
                "neutral_current": MeasurementPhase.N,
            }
            if set(configuration.input_channel_ids) != set(expected_inputs):
                raise DomainError(
                    code="PROTECTION_64REF_INPUT_SET_INVALID",
                    message="ANSI 64REF requires exactly separate phase_residual_current and neutral_current channels.",
                    details={"element_id": configuration.element_id,
                             "configured_inputs": sorted(configuration.input_channel_ids),
                             "required_inputs": sorted(expected_inputs)},
                )
            active_network_for_64ref = network
            if active_network_for_64ref is None and self._network_provider is not None:
                active_network_for_64ref = self._network_provider()
            if active_network_for_64ref is None:
                raise DomainError(
                    code="PROTECTION_64REF_NETWORK_UNAVAILABLE",
                    message="ANSI 64REF source validation requires the authoritative Core Network.",
                    details={"element_id": configuration.element_id},
                )
            source_instruments = set()
            for input_name, expected_phase in expected_inputs.items():
                channel_id = configuration.input_channel_ids[input_name]
                channel = active_channels.get(channel_id)
                if (
                    channel is None
                    or channel.signal_type is not MeasurementSignalType.CURRENT
                    or channel.phase is not expected_phase
                    or channel.unit != "A"
                    or not channel.available
                    or channel.quality is not MeasurementQuality.GOOD
                    or not channel.source_id
                ):
                    raise DomainError(
                        code="PROTECTION_64REF_CHANNEL_CONTRACT_INVALID",
                        message=f"ANSI 64REF input {input_name!r} violates its current/phase/unit/quality contract.",
                        details={"element_id": configuration.element_id, "input_name": input_name,
                                 "channel_id": channel_id},
                    )
                try:
                    source_instrument = active_network_for_64ref.get_by_identity(channel.source_id)
                except (KeyError, ValueError) as exc:
                    raise ResourceError(
                        code="PROTECTION_64REF_INSTRUMENT_NOT_FOUND",
                        message=f"ANSI 64REF source CT not found: {channel.source_id}",
                        details={"element_id": configuration.element_id, "input_name": input_name,
                                 "instrument_id": channel.source_id},
                    ) from exc
                if not isinstance(source_instrument, CurrentTransformer):
                    raise DomainError(
                        code="PROTECTION_64REF_SOURCE_NOT_CT",
                        message="ANSI 64REF inputs must reference authoritative CurrentTransformer instruments.",
                        details={"element_id": configuration.element_id, "input_name": input_name,
                                 "instrument_id": channel.source_id,
                                 "actual_type": type(source_instrument).__name__},
                    )
                source_instruments.add(channel.source_id)
            if len(source_instruments) != 2:
                raise DomainError(
                    code="PROTECTION_64REF_SOURCE_IDENTITY_COLLISION",
                    message="ANSI 64REF phase-residual and neutral-current inputs must come from distinct CT instruments.",
                    details={"element_id": configuration.element_id,
                             "source_instrument_ids": sorted(source_instruments)},
                )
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

    def record_transformer_differential_association_lifecycle(self, record: Any) -> ProtectionMeasurementBinding:
        """Persist a new verified lifecycle revision for one transformer CT binding."""
        from core.protection.transformer_differential_association_lifecycle import (
            TransformerDifferentialAssociationLifecycle,
        )
        if not isinstance(record, TransformerDifferentialAssociationLifecycle):
            raise TypeError("record must be TransformerDifferentialAssociationLifecycle.")
        active = self._require_configuration()
        try:
            binding = active.get_measurement_binding(record.binding_id)
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_MEASUREMENT_BINDING_NOT_FOUND",
                message=f"Protection measurement binding not found: {record.binding_id}",
                details={"binding_id": record.binding_id},
            ) from exc
        network = self._network_provider() if self._network_provider is not None else None
        if network is None:
            raise DomainError(
                code="PROTECTION_TRANSFORMER_ASSOCIATION_NETWORK_UNAVAILABLE",
                message="Persisting transformer association lifecycle evidence requires the authoritative Core Network.",
                details={"binding_id": binding.binding_id},
            )
        try:
            transformer = network.get_by_identity(record.transformer_id)
            ct = network.get_by_identity(record.ct_id)
        except (KeyError, ValueError) as exc:
            raise ResourceError(
                code="PROTECTION_TRANSFORMER_ASSOCIATION_EQUIPMENT_NOT_FOUND",
                message="Transformer differential association equipment identity is not present in the active Network.",
                details={"binding_id": binding.binding_id, "transformer_id": record.transformer_id,
                         "ct_id": record.ct_id},
            ) from exc
        scheme_matches = tuple(
            scheme for scheme in active.differential_schemes
            if scheme.scheme_id == record.scheme_id
            and binding.binding_id in scheme.measurement_binding_ids
        )
        if len(scheme_matches) != 1 or scheme_matches[0].protected_object_id != record.transformer_id:
            raise DomainError(
                code="PROTECTION_TRANSFORMER_ASSOCIATION_SCHEME_MISMATCH",
                message="Lifecycle evidence must belong to the active differential scheme protecting this exact transformer.",
                details={"binding_id": binding.binding_id, "scheme_id": record.scheme_id},
            )
        if (
            not transformer.in_service
            or not ct.in_service
            or transformer.id != binding.source_equipment_id
            or ct.id != binding.instrument_id
            or binding.instrument_ratio != ct.ratio
            or transformer.equipment_incarnation_id != record.transformer_incarnation_id
            or ct.equipment_incarnation_id != record.ct_incarnation_id
            or ct.polarity.value != record.ct_polarity
            or ct.primary_rated_current_a != record.ct_primary_rated_current_a
            or ct.secondary_rated_current_a != record.ct_secondary_rated_current_a
            or binding.instrument_primary_side != record.ct_primary_side
            or binding.instrument_primary_component_fingerprint != record.ct_primary_component_fingerprint
            or binding.source_endpoint_reference.terminal_role != record.winding_terminal_role
            or binding.electrical_side.strip().upper() != record.winding_side
            or binding.phase_or_sequence.strip().upper() != record.phase_or_sequence
        ):
            raise DomainError(
                code="PROTECTION_TRANSFORMER_ASSOCIATION_SNAPSHOT_MISMATCH",
                message="Lifecycle evidence does not match the current Transformer, CT and binding snapshot.",
                details={"binding_id": binding.binding_id},
            )
        if record.status != "ACTIVE":
            raise DomainError(
                code="PROTECTION_TRANSFORMER_ASSOCIATION_NOT_ACTIVE",
                message="Only a freshly verified ACTIVE association lifecycle revision can be recorded.",
                details={"binding_id": binding.binding_id, "status": record.status},
            )
        try:
            replacement = binding.with_transformer_differential_association_lifecycle(record)
            active.replace_measurement_binding(replacement)
        except (TypeError, ValueError, KeyError) as exc:
            raise DomainError(
                code="PROTECTION_TRANSFORMER_ASSOCIATION_PERSISTENCE_FAILED",
                message="Transformer differential association lifecycle could not be persisted.",
                details={"binding_id": binding.binding_id, "diagnostic": str(exc)},
            ) from exc
        return replacement

    def reconcile_transformer_differential_association_lifecycle(
        self, *, binding_id: str
    ) -> tuple[str, ...]:
        """Compare persisted association evidence with live equipment and invalidate stale evidence."""
        active = self._require_configuration()
        try:
            binding = active.get_measurement_binding(binding_id)
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_MEASUREMENT_BINDING_NOT_FOUND",
                message=f"Protection measurement binding not found: {binding_id}",
                details={"binding_id": binding_id},
            ) from exc
        record = binding.transformer_differential_association_lifecycle
        if record is None:
            return ("transformer differential association lifecycle evidence is not persisted",)
        if record.status != "ACTIVE":
            return (f"transformer differential association lifecycle is {record.status}",)
        network = self._network_provider() if self._network_provider is not None else None
        if network is None:
            return ("active Core Network is unavailable; association lifecycle cannot be reconciled",)
        diagnostics = []
        try:
            transformer = network.get_by_identity(record.transformer_id)
            ct = network.get_by_identity(record.ct_id)
        except (KeyError, ValueError):
            diagnostics.append("transformer or CT identity is no longer present in the active Network")
        else:
            scheme_matches = tuple(
                scheme for scheme in active.differential_schemes
                if scheme.scheme_id == record.scheme_id
                and binding.binding_id in scheme.measurement_binding_ids
                and scheme.protected_object_id == record.transformer_id
            )
            checks = (
                (len(scheme_matches) == 1, "active differential scheme membership or protected transformer changed"),
                (binding.source_equipment_id == record.transformer_id,
                 "binding transformer identity changed"),
                (binding.instrument_id == record.ct_id, "binding CT identity changed"),
                (binding.instrument_ratio == ct.ratio, "binding CT ratio changed"),
                (binding.electrical_side.strip().upper() == record.winding_side,
                 "transformer winding side changed"),
                (transformer.equipment_incarnation_id == record.transformer_incarnation_id,
                 "transformer equipment incarnation changed"),
                (ct.equipment_incarnation_id == record.ct_incarnation_id,
                 "CT equipment incarnation changed"),
                (ct.polarity.value == record.ct_polarity, "CT physical polarity changed"),
                (ct.primary_rated_current_a == record.ct_primary_rated_current_a,
                 "CT primary rated current changed"),
                (ct.secondary_rated_current_a == record.ct_secondary_rated_current_a,
                 "CT secondary rated current changed"),
                (binding.instrument_primary_side == record.ct_primary_side,
                 "CT primary-side association changed"),
                (binding.instrument_primary_component_fingerprint == record.ct_primary_component_fingerprint,
                 "CT primary topology fingerprint changed"),
                (binding.source_endpoint_reference.terminal_role == record.winding_terminal_role,
                 "transformer winding terminal role changed"),
                (binding.phase_or_sequence.strip().upper() == record.phase_or_sequence,
                 "phase/sequence membership changed"),
                (transformer.in_service and ct.in_service, "transformer or CT is out of service"),
            )
            diagnostics.extend(message for valid, message in checks if not valid)
        if diagnostics:
            replacement = binding.invalidate_transformer_differential_association(
                "; ".join(diagnostics)
            )
            active.replace_measurement_binding(replacement)
            return tuple(diagnostics)
        return ()

    def invalidate_transformer_differential_association(
        self, *, binding_id: str, reason: str
    ) -> ProtectionMeasurementBinding:
        """Persist an explicit invalidation revision for a transformer 87T CT binding.

        This changes only Protection project association metadata. It does not
        mutate physical equipment, topology, commissioning state or relay state.
        """
        if not isinstance(binding_id, str) or not binding_id.strip():
            raise ValueError("binding_id must be a non-empty string.")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("reason must be a non-empty string.")
        active = self._require_configuration()
        try:
            binding = active.get_measurement_binding(binding_id.strip())
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_MEASUREMENT_BINDING_NOT_FOUND",
                message=f"Protection measurement binding not found: {binding_id}",
                details={"binding_id": binding_id},
            ) from exc
        if binding.source_endpoint_reference.equipment_type is None or (
            binding.source_endpoint_reference.equipment_type.value != "transformer"
        ):
            raise DomainError(
                code="PROTECTION_TRANSFORMER_ASSOCIATION_TARGET_INVALID",
                message="Transformer differential association invalidation requires a transformer source endpoint.",
                details={"binding_id": binding.binding_id},
            )
        try:
            replacement = binding.invalidate_transformer_differential_association(reason)
            active.replace_measurement_binding(replacement)
        except (TypeError, ValueError, KeyError) as exc:
            raise DomainError(
                code="PROTECTION_TRANSFORMER_ASSOCIATION_INVALIDATION_FAILED",
                message="Transformer differential association could not be invalidated.",
                details={"binding_id": binding.binding_id, "diagnostic": str(exc)},
            ) from exc
        return replacement

    def validate_measurement_binding_associations(
        self,
        network: Network | None = None,
    ) -> tuple[str, ...]:
        """Revalidate persisted CT P1/P2 association identities against live topology."""
        active = self._require_configuration()
        if active_channels is not None and code == "64REF":
            expected_inputs = {
                "phase_residual_current": MeasurementPhase.ZERO_SEQUENCE,
                "neutral_current": MeasurementPhase.N,
            }
            if set(configuration.input_channel_ids) != set(expected_inputs):
                raise DomainError(
                    code="PROTECTION_64REF_INPUT_SET_INVALID",
                    message="ANSI 64REF requires exactly separate phase_residual_current and neutral_current channels.",
                    details={"element_id": configuration.element_id,
                             "configured_inputs": sorted(configuration.input_channel_ids),
                             "required_inputs": sorted(expected_inputs)},
                )
            active_network_for_64ref = network
            if active_network_for_64ref is None and self._network_provider is not None:
                active_network_for_64ref = self._network_provider()
            if active_network_for_64ref is None:
                raise DomainError(
                    code="PROTECTION_64REF_NETWORK_UNAVAILABLE",
                    message="ANSI 64REF source validation requires the authoritative Core Network.",
                    details={"element_id": configuration.element_id},
                )
            source_instruments = set()
            for input_name, expected_phase in expected_inputs.items():
                channel_id = configuration.input_channel_ids[input_name]
                channel = active_channels.get(channel_id)
                if (
                    channel is None
                    or channel.signal_type is not MeasurementSignalType.CURRENT
                    or channel.phase is not expected_phase
                    or channel.unit != "A"
                    or not channel.available
                    or channel.quality is not MeasurementQuality.GOOD
                    or not channel.source_id
                ):
                    raise DomainError(
                        code="PROTECTION_64REF_CHANNEL_CONTRACT_INVALID",
                        message=f"ANSI 64REF input {input_name!r} violates its current/phase/unit/quality contract.",
                        details={"element_id": configuration.element_id, "input_name": input_name,
                                 "channel_id": channel_id},
                    )
                try:
                    source_instrument = active_network_for_64ref.get_by_identity(channel.source_id)
                except (KeyError, ValueError) as exc:
                    raise ResourceError(
                        code="PROTECTION_64REF_INSTRUMENT_NOT_FOUND",
                        message=f"ANSI 64REF source CT not found: {channel.source_id}",
                        details={"element_id": configuration.element_id, "input_name": input_name,
                                 "instrument_id": channel.source_id},
                    ) from exc
                if not isinstance(source_instrument, CurrentTransformer):
                    raise DomainError(
                        code="PROTECTION_64REF_SOURCE_NOT_CT",
                        message="ANSI 64REF inputs must reference authoritative CurrentTransformer instruments.",
                        details={"element_id": configuration.element_id, "input_name": input_name,
                                 "instrument_id": channel.source_id,
                                 "actual_type": type(source_instrument).__name__},
                    )
                source_instruments.add(channel.source_id)
            if len(source_instruments) != 2:
                raise DomainError(
                    code="PROTECTION_64REF_SOURCE_IDENTITY_COLLISION",
                    message="ANSI 64REF phase-residual and neutral-current inputs must come from distinct CT instruments.",
                    details={"element_id": configuration.element_id,
                             "source_instrument_ids": sorted(source_instruments)},
                )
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

    def resolve_transformer_differential_ct_associations(self, scheme_id: str, *, allow_incomplete: bool = False):
        """Resolve explicit transformer HV/LV CT membership without evaluating 87T."""
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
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
        if scheme.protected_object_type != "transformer":
            raise DomainError(
                code="PROTECTION_TRANSFORMER_DIFFERENTIAL_TARGET_INVALID",
                message="Transformer CT association resolution requires a transformer differential scheme.",
                details={"scheme_id": scheme.scheme_id, "protected_object_type": scheme.protected_object_type},
            )
        network = self._network_provider() if self._network_provider is not None else None
        if network is None:
            raise DomainError(
                code="PROTECTION_TRANSFORMER_DIFFERENTIAL_NETWORK_UNAVAILABLE",
                message="Transformer CT association resolution requires the authoritative Core Network.",
                details={"scheme_id": scheme.scheme_id},
            )
        try:
            transformer = network.get_by_identity(scheme.protected_object_id)
        except (KeyError, ValueError) as exc:
            raise ResourceError(
                code="PROTECTION_TRANSFORMER_NOT_FOUND",
                message=f"Protected transformer not found: {scheme.protected_object_id}",
                details={"scheme_id": scheme.scheme_id, "transformer_id": scheme.protected_object_id},
            ) from exc
        if not isinstance(transformer, Transformer):
            raise DomainError(
                code="PROTECTION_TRANSFORMER_TARGET_NOT_TRANSFORMER",
                message="Differential scheme target does not resolve to a Core Transformer.",
                details={"scheme_id": scheme.scheme_id, "transformer_id": scheme.protected_object_id},
            )
        topology_diagnostics = self.validate_measurement_binding_associations(network)
        relevant_diagnostics = tuple(
            diagnostic for diagnostic in topology_diagnostics
            if any(f"binding={binding_id!r}" in diagnostic for binding_id in scheme.measurement_binding_ids)
        )
        if relevant_diagnostics:
            raise DomainError(
                code="PROTECTION_TRANSFORMER_DIFFERENTIAL_CT_TOPOLOGY_INVALID",
                message="Transformer differential CT primary-side associations require explicit topology reconciliation.",
                details={"scheme_id": scheme.scheme_id, "diagnostics": relevant_diagnostics},
            )
        bindings = {}
        current_transformers = {}
        for binding_id in scheme.measurement_binding_ids:
            try:
                binding = active.get_measurement_binding(binding_id)
            except KeyError as exc:
                if allow_incomplete:
                    continue
                raise ResourceError(
                    code="PROTECTION_DIFFERENTIAL_BINDING_NOT_FOUND",
                    message=f"Transformer differential binding not found: {binding_id}",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id},
                ) from exc
            bindings[binding_id] = binding
            try:
                instrument = network.get_by_identity(binding.instrument_id)
            except (KeyError, ValueError) as exc:
                raise ResourceError(
                    code="PROTECTION_DIFFERENTIAL_CT_NOT_FOUND",
                    message=f"Transformer differential CT not found: {binding.instrument_id}",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id,
                             "instrument_id": binding.instrument_id},
                ) from exc
            if not isinstance(instrument, CurrentTransformer):
                raise DomainError(
                    code="PROTECTION_DIFFERENTIAL_INSTRUMENT_NOT_CT",
                    message="Transformer differential binding instrument must resolve to a Core CurrentTransformer.",
                    details={"scheme_id": scheme.scheme_id, "binding_id": binding_id,
                             "instrument_id": binding.instrument_id},
                )
            current_transformers[instrument.id] = instrument
        try:
            return resolve_transformer_differential_ct_associations(
                transformer=transformer,
                scheme=scheme,
                bindings=bindings,
                current_transformers=current_transformers,
                allow_incomplete=allow_incomplete,
            )
        except (TypeError, ValueError) as exc:
            raise DomainError(
                code="PROTECTION_TRANSFORMER_DIFFERENTIAL_CT_ASSOCIATION_INVALID",
                message="Transformer differential winding-to-CT association evidence is incomplete or inconsistent.",
                details={"scheme_id": scheme.scheme_id, "diagnostic": str(exc)},
            ) from exc

    def project_transformer_differential_association_readiness(self, scheme_id: str):
        """Return read-only 87T association readiness from live resolver and persisted evidence."""
        from core.protection.transformer_differential_association_readiness import (
            project_transformer_differential_association_readiness,
        )
        if not isinstance(scheme_id, str) or not scheme_id.strip():
            raise ValueError("scheme_id must be a non-empty string.")
        active = self._require_configuration()
        try:
            scheme = active.get_differential_scheme(scheme_id.strip())
        except KeyError as exc:
            raise ResourceError(
                code="PROTECTION_DIFFERENTIAL_SCHEME_NOT_FOUND",
                message=f"Differential protection scheme not found: {scheme_id}",
                details={"scheme_id": scheme_id},
            ) from exc
        # Readiness is a diagnostic projection: permit absent members to flow
        # through as missing evidence rather than aborting the entire projection.
        associations = self.resolve_transformer_differential_ct_associations(
            scheme.scheme_id, allow_incomplete=True
        )
        bindings = {}
        for binding_id in scheme.measurement_binding_ids:
            try:
                bindings[binding_id] = active.get_measurement_binding(binding_id)
            except KeyError:
                # The projection owns the MISSING state; no binding is fabricated.
                continue
        return project_transformer_differential_association_readiness(
            scheme_id=scheme.scheme_id,
            required_binding_ids=scheme.measurement_binding_ids,
            associations=associations,
            bindings=bindings,
            current_directions=scheme.current_directions,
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
