# ============================================================
# File: core/application/services/measurement_channel_service.py
# GridForge V2 — Application Measurement Channel Lifecycle Service
# Author: Subhendu Mishra
# ============================================================

"""Application-owned, project-scoped logical measurement lifecycle."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from threading import RLock
from typing import Any, Callable

from core.application.endpoint_resolver import resolve_terminal_reference
from core.application.results import ApplicationResult
from core.application.instrumentation import ProjectInstrumentationCollection, validate_instrumentation_targets
from core.application.transaction import Transaction
from core.model import CurrentTransformer, EndpointReference, EquipmentType
from core.measurement.measurement_channel import (
    MeasurementChannel,
    MeasurementPhase,
    MeasurementQuality,
    MeasurementSignalType,
)
from core.measurement.measurement_provisioning import MeasurementProvisioning
from core.measurement.measurement_source_reference import MeasurementSourceReference
from core.network.network import Network
from core.network.voltage_instrument_measurement_association import VoltageInstrumentMeasurementAssociationResolver


@dataclass(frozen=True, slots=True)
class MeasurementSampleAttestation:
    """Signed producer envelope; payload_digest binds the exact raw adapter payload.

    The deployment trust adapter must cryptographically verify the complete
    envelope, including payload_digest; digest equality alone is not trust.
    """

    producer_id: str
    project_id: str
    activation_generation: int
    timestamp: float
    timestamp_domain: str
    sample_sequence: int
    signature: str
    channel_id: str
    quality: MeasurementQuality
    available: bool
    payload_digest: str | None = None

    def __post_init__(self) -> None:
        for name in ("producer_id", "project_id", "timestamp_domain", "signature", "channel_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if isinstance(self.sample_sequence, bool) or not isinstance(self.sample_sequence, int) or self.sample_sequence < 0:
            raise ValueError("sample_sequence must be a non-negative integer.")
        if isinstance(self.timestamp, bool) or not isinstance(self.timestamp, (int, float)) or not math.isfinite(self.timestamp):
            raise ValueError("timestamp must be finite.")
        if not isinstance(self.quality, MeasurementQuality):
            raise TypeError("quality must be a MeasurementQuality.")
        if not isinstance(self.available, bool):
            raise TypeError("available must be bool.")
        if self.payload_digest is not None:
            if (not isinstance(self.payload_digest, str) or len(self.payload_digest) != 64
                    or any(character not in "0123456789abcdef" for character in self.payload_digest)):
                raise ValueError("payload_digest must be a lowercase SHA-256 hex digest.")


class MeasurementChannelService:
    """Own the active project's authoritative MeasurementChannel collection.

    This service owns lifecycle/orchestration only. Core construction remains
    exclusively behind MeasurementProvisioning and the physical Network owns
    the source equipment and terminals.
    """

    def __init__(
        self,
        *,
        source_verifier: Callable[[MeasurementSampleAttestation, MeasurementChannel, float | complex], bool] | None = None,
        clock: Callable[[], float] | None = None,
        clock_domain: str | None = None,
        max_source_clock_skew_seconds: float = 2.0,
        execution_lock: Any | None = None,
    ) -> None:
        if source_verifier is not None and not callable(source_verifier):
            raise TypeError("source_verifier must be callable when provided.")
        if clock is not None and not callable(clock):
            raise TypeError("clock must be callable when provided.")
        if clock_domain is not None and (not isinstance(clock_domain, str) or not clock_domain.strip() or clock_domain != clock_domain.strip()):
            raise ValueError("clock_domain must be a canonical non-empty string.")
        if isinstance(max_source_clock_skew_seconds, bool) or not isinstance(max_source_clock_skew_seconds, (int, float)) or not math.isfinite(max_source_clock_skew_seconds) or max_source_clock_skew_seconds <= 0:
            raise ValueError("max_source_clock_skew_seconds must be finite and positive.")
        self._source_verifier = source_verifier
        self._clock = clock
        self._clock_domain = clock_domain
        self._max_source_clock_skew_seconds = float(max_source_clock_skew_seconds)
        self._execution_lock = execution_lock if execution_lock is not None else RLock()
        self._sample_update_authority = object()
        self._context: Any | None = None
        self._project_id: str | None = None
        self._activation_generation = 0
        self._channel_usage_validator: Callable[[str], bool] | None = None
        self._network: Network | None = None
        self._channels: dict[str, MeasurementChannel] = {}
        self._sample_published_handler: Callable[[str, float, float, str], Any] | None = None

    def bind_sample_published_handler(
        self,
        handler: Callable[[str, float, float, str], Any] | None,
    ) -> None:
        """Bind the Application-owned protection trigger to trusted sample ingress."""
        if handler is not None and not callable(handler):
            raise TypeError("sample-published handler must be callable or None.")
        self._sample_published_handler = handler

    def bind_execution_lock(self, execution_lock: Any) -> None:
        """Use the Application command lock so publication cannot race breaker authorization."""
        if not callable(getattr(execution_lock, "__enter__", None)) or not callable(getattr(execution_lock, "__exit__", None)):
            raise TypeError("execution_lock must be a context-manager lock.")
        self._execution_lock = execution_lock

    def bind_channel_usage_validator(self, validator: Callable[[str], bool] | None) -> None:
        """Bind Application-owned reference validation for safe channel edits."""
        if validator is not None and not callable(validator):
            raise TypeError("channel usage validator must be callable or None.")
        self._channel_usage_validator = validator

    @property
    def clock_domain(self) -> str | None:
        """Trusted clock-domain identity used for authenticated live sample ingress."""
        return self._clock_domain

    @property
    def project_id(self) -> str | None:
        return self._project_id

    @property
    def activation_generation(self) -> int:
        return self._activation_generation

    @property
    def network(self) -> Network | None:
        """Network identity to which the active channel registry was provisioned."""
        return self._network

    @property
    def channels(self) -> Mapping[str, MeasurementChannel]:
        return dict(self._channels)

    def get(self, channel_id: str) -> MeasurementChannel | None:
        return self._channels.get(self._normalize_id(channel_id))

    def require(self, channel_id: str) -> MeasurementChannel:
        normalized = self._normalize_id(channel_id)
        try:
            return self._channels[normalized]
        except KeyError as exc:
            raise KeyError(f"PROTECTION_CHANNEL_NOT_FOUND: MeasurementChannel '{normalized}' is not available.") from exc

    def validate_references(self, channel_ids: Sequence[str]) -> None:
        for channel_id in channel_ids:
            self.require(channel_id)

    def publish_sample(
        self,
        channel_id: str,
        value: float | complex,
        *,
        attestation: MeasurementSampleAttestation,
        quality: MeasurementQuality,
        available: bool = True,
    ) -> Any:
        """Publish only a signed, project-bound sample with trusted clock validation.

        The deployment verifier must authenticate producer identity and the
        complete attestation/value tuple, including payload_digest when supplied
        (for example, using a device certificate and signature). The acquisition
        runtime independently checks raw payload/digest equality before conversion.
        Caller-supplied clock labels alone are never trusted.
        """
        with self._execution_lock:
            if self._source_verifier is None or self._clock is None or self._clock_domain is None:
                raise PermissionError("Trusted measurement source verification and clock authority are not configured.")
            if not isinstance(attestation, MeasurementSampleAttestation):
                raise TypeError("attestation must be MeasurementSampleAttestation.")
            if not isinstance(quality, MeasurementQuality):
                raise TypeError("quality must be MeasurementQuality.")
            if not isinstance(available, bool):
                raise TypeError("available must be bool.")
            channel = self.require(channel_id)
            if attestation.channel_id != channel.id:
                raise PermissionError("Measurement attestation is bound to a different channel identity.")
            if attestation.quality is not quality or attestation.available is not available:
                raise PermissionError("Published quality/availability must exactly match the signed measurement attestation.")
            if getattr(channel, "producer_id", None) != attestation.producer_id:
                raise PermissionError("Measurement producer identity does not match the configured channel producer.")
            if attestation.project_id != self._project_id or attestation.activation_generation != self._activation_generation:
                raise PermissionError("Measurement attestation belongs to a different project activation.")
            if attestation.timestamp_domain != self._clock_domain or channel.timestamp_domain != self._clock_domain:
                raise PermissionError("Measurement source clock domain does not match the trusted Application clock domain.")
            try:
                trusted_now = self._clock()
            except Exception as exc:
                raise PermissionError("Trusted measurement clock is unavailable.") from exc
            if isinstance(trusted_now, bool) or not isinstance(trusted_now, (int, float)) or not math.isfinite(trusted_now):
                raise PermissionError("Trusted measurement clock returned an invalid timestamp.")
            if attestation.timestamp > trusted_now + self._max_source_clock_skew_seconds:
                raise PermissionError("Measurement source timestamp is too far ahead of the trusted clock.")
            try:
                verified = self._source_verifier(attestation, channel, value)
            except Exception as exc:
                raise PermissionError("Measurement source attestation verification failed.") from exc
            if verified is not True:
                raise PermissionError("Measurement source attestation was not authenticated.")
            # A PT/CVT may be withdrawn or its primary topology changed after
            # channel activation. Re-resolve its live association only after
            # the producer envelope has been authenticated, but before any
            # available sample can mutate the trusted measurement channel.
            # Authenticated unavailable transitions remain publishable so the
            # acquisition layer can report loss of source availability.
            if available and self._is_voltage_instrument_channel(channel):
                self._validate_live_voltage_source(channel)
            if channel.sample_sequence is not None and attestation.sample_sequence <= channel.sample_sequence:
                raise ValueError("Measurement sample sequence must increase monotonically.")
            if channel.timestamp is not None and attestation.timestamp < channel.timestamp:
                raise ValueError("Measurement source timestamp cannot move backwards.")
            channel.update(
                value,
                _authority=self._sample_update_authority,
                timestamp=float(attestation.timestamp),
                timestamp_domain=attestation.timestamp_domain,
                quality=quality,
                available=available,
                sample_sequence=attestation.sample_sequence,
            )
            handler = self._sample_published_handler
            if handler is not None:
                return handler(
                    channel.id,
                    float(attestation.timestamp),
                    float(trusted_now),
                )
            return None

    def publish_unavailable(
        self,
        channel_id: str,
        *,
        attestation: MeasurementSampleAttestation,
        quality: MeasurementQuality = MeasurementQuality.UNKNOWN,
    ) -> Any:
        """Publish an authenticated unavailable transition without inventing a value.

        The signed attestation declares available=False and binds the unavailable
        event (the acquisition runtime uses the digest of an empty raw payload).
        The retained channel value is passed only to preserve Core's required
        numeric storage contract; a verifier must not treat it as a new sample
        when available=False. Consumers must use validity, not that retained
        value, as the live-state authority.
        """
        if quality not in (MeasurementQuality.UNKNOWN, MeasurementQuality.INVALID):
            raise ValueError("Unavailable transitions require UNKNOWN or INVALID quality.")
        channel = self.require(channel_id)
        if not isinstance(attestation, MeasurementSampleAttestation):
            raise TypeError("attestation must be MeasurementSampleAttestation.")
        if attestation.available:
            raise PermissionError("Unavailable transition requires an attestation with available=False.")
        return self.publish_sample(
            channel.id, channel.raw_value, attestation=attestation,
            quality=quality, available=False,
        )

    def activate(
        self,
        context: Any | None,
        network: Network,
        definitions: Sequence[Mapping[str, Any]] = (),
        generation: int = 0,
        instrumentation: ProjectInstrumentationCollection | None = None,
    ) -> Any:
        """Reconstruct candidate project channels and return one rollback callback.

        Candidate instrumentation is passed explicitly by project lifecycle;
        it is not read from the currently active Application facade.
        """
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 0:
            raise ValueError("Measurement activation generation must be a non-negative integer.")
        if context is not None and generation < 1:
            raise ValueError("An active project measurement registry requires a positive activation generation.")
        if context is None:
            if definitions:
                raise ValueError("A project-less measurement activation cannot contain channel definitions.")
            if instrumentation is not None:
                raise ValueError("A project-less measurement activation cannot contain instrumentation.")
            next_channels: dict[str, MeasurementChannel] = {}
            next_project_id = None
        else:
            if not isinstance(network, Network):
                raise TypeError("network must be a Network.")
            if instrumentation is None:
                instrumentation = ProjectInstrumentationCollection(context.project_id)
            if not isinstance(instrumentation, ProjectInstrumentationCollection):
                raise TypeError("instrumentation must be a ProjectInstrumentationCollection.")
            if instrumentation.project_id != context.project_id:
                raise ValueError("Candidate instrumentation belongs to a different project.")
            validate_instrumentation_targets(instrumentation, network)
            next_channels = {}
            next_project_id = context.project_id
            provisioned_source_installations: set[str] = set()
            for definition in definitions:
                channel = self._provision_definition(context, network, definition, instrumentation=instrumentation)
                if channel.id in next_channels:
                    raise ValueError(f"Duplicate measurement channel ID: {channel.id}")
                if isinstance(channel.source_reference, MeasurementSourceReference):
                    installation_id = channel.source_installation_id
                    if installation_id in provisioned_source_installations:
                        raise ValueError(
                            f"Physical source installation {installation_id!r} is assigned to more than one MeasurementChannel."
                        )
                    provisioned_source_installations.add(installation_id)
                if isinstance(channel.source, CurrentTransformer):
                    self._validate_ct_channel_definition(definition, channel, existing_channels=next_channels)
                    channel.reset(
                        0.0, quality=MeasurementQuality.UNKNOWN, available=False,
                        timestamp=None, sample_sequence=None,
                    )
                elif (
                    channel.signal_type is MeasurementSignalType.TEMPERATURE
                    and not isinstance(channel.source_reference, MeasurementSourceReference)
                ):
                    self._validate_temperature_channel_definition(definition, channel)
                    channel.reset(
                        0.0, quality=MeasurementQuality.UNKNOWN, available=False,
                        timestamp=None, sample_sequence=None,
                    )
                elif str(getattr(channel.source, "element_type", type(channel.source).__name__)).strip().upper() in {"PT", "CVT"}:
                    self._validate_voltage_channel_definition(
                        definition, channel, existing_channels=next_channels, network=network
                    )
                    channel.reset(
                        0.0, quality=MeasurementQuality.UNKNOWN, available=False,
                        timestamp=None, sample_sequence=None,
                    )
                # Bind immutable producer identity before sealing the channel.
                channel.producer_id = self._normalize_optional_id(definition.get("producer_id"))
                channel._bind_sample_update_authority(self._sample_update_authority)
                next_channels[channel.id] = channel

        previous = self.snapshot_state()
        self._context = context
        self._project_id = next_project_id
        self._activation_generation = generation if context is not None else 0
        self._network = network if context is not None else None
        self._channels = next_channels

        def rollback() -> None:
            self.restore_state(previous)

        return rollback

    def snapshot_state(self) -> tuple[Any | None, str | None, int, Network | None, dict[str, MeasurementChannel]]:
        """Capture the exact live channel authority for transactional compensation.

        The registry and channel objects are retained by reference. This is
        intentionally not a serialized definition snapshot: channel identity,
        live sample values, quality, timestamps, availability and sequence state
        remain untouched and are restored together with project provenance.
        """
        return (
            self._context,
            self._project_id,
            self._activation_generation,
            self._network,
            self._channels,
        )

    def restore_state(
        self,
        snapshot: tuple[Any | None, str | None, int, Network | None, dict[str, MeasurementChannel]],
    ) -> None:
        """Restore an exact previously captured authority; safe to repeat."""
        if not isinstance(snapshot, tuple) or len(snapshot) != 5:
            raise TypeError("Measurement channel snapshot must be a five-item state tuple.")
        context, project_id, generation, network, channels = snapshot
        if project_id is not None and not isinstance(project_id, str):
            raise TypeError("Measurement channel snapshot project identity is invalid.")
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 0:
            raise TypeError("Measurement channel snapshot activation generation is invalid.")
        if not isinstance(channels, dict):
            raise TypeError("Measurement channel snapshot registry is invalid.")
        if project_id is not None and not isinstance(network, Network):
            raise TypeError("Active measurement channel snapshot requires its original Network.")
        self._context = context
        self._project_id = project_id
        self._activation_generation = generation
        self._network = network
        self._channels = channels

    def deactivate(self) -> None:
        self._context = None
        self._project_id = None
        self._activation_generation = 0
        self._network = None
        self._channels = {}

    def serialize_definitions(self) -> list[dict[str, Any]]:
        """Return persistent configuration only; live sample state is excluded."""
        return [self._serialize_channel(self._channels[channel_id]) for channel_id in sorted(self._channels)]

    def create_channel(
        self, *, definition: Mapping[str, Any], transaction: Transaction,
    ) -> ApplicationResult[str]:
        """Author one explicitly configured CT or PT/CVT secondary channel transactionally."""
        self._require_transaction(transaction)
        with self._execution_lock:
            channel = self._build_configured_channel(definition)
            if channel.id in self._channels:
                raise ValueError(f"Measurement channel already exists: {channel.id}")
            previous = self._channels
            next_channels = dict(previous)
            next_channels[channel.id] = channel
            transaction.record_undo(lambda previous=previous: self._restore_channels(previous))
            self._channels = next_channels
            source_type = str(
                getattr(channel.source, "element_type", type(channel.source).__name__)
            ).strip().upper()
            return ApplicationResult.success_result(
                value=channel.id,
                message=(
                    f"{source_type} secondary voltage measurement channel created: {channel.id}"
                    if source_type in {"PT", "CVT"}
                    else f"CT secondary current measurement channel created: {channel.id}"
                ),
                metadata={
                    "channel_id": channel.id,
                    "source_id": channel.source_id,
                    "source_type": source_type,
                    "terminal_role": channel.source_terminal.terminal_role,
                    "signal_type": channel.signal_type.value,
                    "phase": channel.phase.value,
                    "unit": channel.unit,
                },
            )

    def create_temperature_channel(
        self, *, definition: Mapping[str, Any], transaction: Transaction,
    ) -> ApplicationResult[str]:
        """Author a temperature engineering channel from an explicit source terminal."""
        self._require_transaction(transaction)
        with self._execution_lock:
            channel = self._build_temperature_channel(definition)
            if channel.id in self._channels:
                raise ValueError(f"Measurement channel already exists: {channel.id}")
            previous = self._channels
            next_channels = dict(previous)
            next_channels[channel.id] = channel
            transaction.record_undo(lambda previous=previous: self._restore_channels(previous))
            self._channels = next_channels
            return ApplicationResult.success_result(
                value=channel.id,
                message=f"Temperature measurement channel created: {channel.id}",
                metadata={"channel_id": channel.id, "source_id": channel.source_id,
                          "terminal_role": channel.source_terminal.terminal_role},
            )

    def _build_temperature_channel(self, definition: Mapping[str, Any]) -> MeasurementChannel:
        if not isinstance(definition, Mapping):
            raise TypeError("Temperature channel definition must be a mapping.")
        if self._context is None or self._network is None or self._project_id != self._context.project_id:
            raise RuntimeError("Temperature channel authoring requires an active project and Network.")
        channel = self._provision_definition(self._context, self._network, definition)
        self._validate_temperature_channel_definition(definition, channel)
        producer_id = self._normalize_optional_id(definition.get("producer_id"))
        channel.producer_id = producer_id
        channel.reset(0.0, quality=MeasurementQuality.UNKNOWN, available=False,
                      timestamp=None, sample_sequence=None)
        channel._bind_sample_update_authority(self._sample_update_authority)
        return channel

    def _validate_temperature_channel_definition(
        self, definition: Mapping[str, Any], channel: MeasurementChannel
    ) -> None:
        if channel.signal_type is not MeasurementSignalType.TEMPERATURE:
            raise ValueError("Temperature measurement channels must expose TEMPERATURE.")
        if channel.phase is not MeasurementPhase.NONE:
            raise ValueError("Temperature measurement channels must use phase NONE.")
        if not channel.unit:
            raise ValueError("Temperature measurement channels require an explicit engineering unit.")
        producer_id = self._normalize_optional_id(definition.get("producer_id"))
        if producer_id is None:
            raise ValueError("Temperature measurement channels require an explicit producer_id.")
        timestamp_domain = definition.get("timestamp_domain")
        if not isinstance(timestamp_domain, str) or not timestamp_domain.strip() or timestamp_domain != timestamp_domain.strip():
            raise ValueError("Temperature measurement channels require an explicit canonical timestamp_domain.")
        if self._clock_domain is None or timestamp_domain != self._clock_domain:
            raise ValueError("Temperature channel timestamp_domain must match the trusted Application clock domain.")
        if "scale" not in definition or "polarity" not in definition or "stale_after" not in definition:
            raise ValueError("Temperature channels require explicit scale, polarity and stale_after settings.")
        if not math.isfinite(float(channel.scale)) or float(channel.scale) <= 0.0:
            raise ValueError("Temperature channel scale must be finite and positive.")
        if float(channel.polarity) not in (-1.0, 1.0):
            raise ValueError("Temperature channel polarity must be +1.0 or -1.0.")
        if channel.stale_after is None or not math.isfinite(float(channel.stale_after)) or float(channel.stale_after) <= 0.0:
            raise ValueError("Temperature channel stale_after must be finite and positive.")
        if not math.isfinite(float(channel.nominal_value)):
            raise ValueError("Temperature channel nominal_value must be finite.")

    def update_channel(
        self, *, channel_id: str, definition: Mapping[str, Any], transaction: Transaction,
    ) -> ApplicationResult[str]:
        """Replace an unbound CT channel definition without mutating a sealed channel."""
        self._require_transaction(transaction)
        normalized_id = self._normalize_id(channel_id)
        with self._execution_lock:
            previous_channel = self.require(normalized_id)
            self._ensure_channel_unbound(normalized_id)
            if not isinstance(definition, Mapping):
                raise TypeError("Measurement channel definition must be a mapping.")
            supplied_id = definition.get("channel_id", definition.get("id", normalized_id))
            if supplied_id is not None and self._normalize_id(supplied_id) != normalized_id:
                raise ValueError("Updating a measurement channel cannot change its identity.")
            supplied_producer = self._normalize_optional_id(
                definition.get("producer_id", previous_channel.producer_id)
            )
            if supplied_producer != previous_channel.producer_id:
                raise ValueError(
                    "Measurement producer identity is immutable after channel activation; "
                    "create a new channel through an explicit producer rebind workflow."
                )
            candidate_data = self._serialize_channel(previous_channel)
            candidate_data.update(dict(definition))
            candidate_data["producer_id"] = previous_channel.producer_id
            candidate_data["channel_id"] = normalized_id
            channel = self._build_configured_channel(candidate_data)
            previous = self._channels
            next_channels = dict(previous)
            next_channels[normalized_id] = channel
            transaction.record_undo(lambda previous=previous: self._restore_channels(previous))
            self._channels = next_channels
            return ApplicationResult.success_result(
                value=channel.id,
                message=f"CT secondary measurement channel updated: {normalized_id}",
                metadata={
                    "channel_id": normalized_id,
                    "source_id": channel.source_id,
                    "terminal_role": channel.source_terminal.terminal_role,
                    "previous_source_id": previous_channel.source_id,
                    "previous_terminal_role": previous_channel.source_terminal.terminal_role,
                },
            )

    def delete_channel(
        self, *, channel_id: str, transaction: Transaction,
    ) -> ApplicationResult[str]:
        """Delete an unbound CT channel; references must be explicitly unbound first."""
        self._require_transaction(transaction)
        normalized_id = self._normalize_id(channel_id)
        with self._execution_lock:
            channel = self.require(normalized_id)
            self._ensure_channel_unbound(normalized_id)
            previous = self._channels
            next_channels = dict(previous)
            del next_channels[normalized_id]
            transaction.record_undo(lambda previous=previous: self._restore_channels(previous))
            self._channels = next_channels
            return ApplicationResult.success_result(
                value=channel.id,
                message=f"CT secondary measurement channel deleted: {normalized_id}",
                metadata={
                    "channel_id": normalized_id,
                    "source_id": channel.source_id,
                    "terminal_role": channel.source_terminal.terminal_role,
                },
            )

    @staticmethod
    def _require_transaction(transaction: Transaction) -> None:
        if not isinstance(transaction, Transaction) or not transaction.active:
            raise TypeError("Measurement channel authoring requires an active Application Transaction.")

    def _restore_channels(self, channels: dict[str, MeasurementChannel]) -> None:
        with self._execution_lock:
            self._channels = channels

    def _ensure_channel_unbound(self, channel_id: str) -> None:
        validator = self._channel_usage_validator
        if validator is None:
            raise RuntimeError(
                "Protection/Control channel-reference validation is not configured; editing or deleting a channel is denied."
            )
        if validator(channel_id):
            raise ValueError(
                f"Measurement channel {channel_id!r} is still referenced by Protection or Control configuration; "
                "unbind every consumer before editing or deleting it."
            )


    def _build_configured_channel(self, definition: Mapping[str, Any]) -> MeasurementChannel:
        """Build only explicitly configured CT-current or PT/CVT-voltage channels."""
        terminal_data = definition.get("source_terminal", definition.get("source_terminal_reference"))
        if not isinstance(terminal_data, Mapping):
            raise ValueError("Measurement channel authoring requires an explicit source_terminal mapping.")
        equipment_type = str(terminal_data.get("equipment_type", "")).strip().lower()
        if equipment_type == "ct":
            return self._build_ct_channel(definition)
        if equipment_type in {"pt", "cvt"}:
            return self._build_voltage_channel(definition)
        raise ValueError("Only explicit CT, PT or CVT secondary channel sources are supported.")

    def _build_voltage_channel(self, definition: Mapping[str, Any]) -> MeasurementChannel:
        """Build a PT/CVT voltage channel from an explicitly selected secondary terminal."""
        if not isinstance(definition, Mapping):
            raise TypeError("Voltage measurement channel definition must be a mapping.")
        if self._context is None or self._network is None or self._project_id != self._context.project_id:
            raise RuntimeError("PT/CVT voltage channel authoring requires an active project and Network.")
        channel_id = self._normalize_id(definition.get("channel_id", definition.get("id")))
        source_id = self._normalize_id(definition.get("source", definition.get("source_id")))
        terminal_data = definition.get("source_terminal", definition.get("source_terminal_reference"))
        if not isinstance(terminal_data, Mapping):
            raise ValueError("PT/CVT voltage channel authoring requires an explicit source_terminal mapping.")
        reference = self._endpoint_reference(terminal_data)
        secondary_data = definition.get("secondary_terminal")
        if not isinstance(secondary_data, Mapping):
            raise ValueError("PT/CVT voltage channels require an explicit complementary secondary_terminal mapping.")
        secondary_reference = self._endpoint_reference(secondary_data)
        source_type = str(getattr(reference.equipment_type, "value", "")).strip().upper()
        roles = {"PT": {"secondary_a", "secondary_b"}, "CVT": {"X1", "X2"}}
        if source_type not in roles or reference.terminal_role not in roles[source_type]:
            raise ValueError("Voltage channels must reference PT secondary_a/secondary_b or CVT X1/X2.")
        if secondary_reference.equipment_type != reference.equipment_type or secondary_reference.equipment_id != source_id:
            raise ValueError("Both PT/CVT secondary terminals must identify the same source equipment.")
        if {reference.terminal_role, secondary_reference.terminal_role} != roles[source_type]:
            raise ValueError("Voltage channel must bind the complete complementary PT/CVT secondary terminal pair.")
        if reference.equipment_id != source_id:
            raise ValueError("PT/CVT source identity does not match source_terminal identity.")
        source = self._network.get_by_identity(source_id)
        actual_type = str(getattr(source, "element_type", type(source).__name__)).strip().upper()
        if actual_type != source_type:
            raise ValueError(f"Measurement source {source_id!r} is not the referenced {source_type}.")
        producer_id = self._normalize_optional_id(definition.get("producer_id"))
        if producer_id is None:
            raise ValueError("PT/CVT voltage channels require an explicit producer_id.")
        channel = self._provision_definition(self._context, self._network, definition)
        self._validate_voltage_channel_definition(definition, channel, existing_channels=self._channels)
        channel.reset(0.0, quality=MeasurementQuality.UNKNOWN, available=False, timestamp=None, sample_sequence=None)
        channel.producer_id = producer_id
        channel._bind_sample_update_authority(self._sample_update_authority)
        return channel

    def _validate_voltage_channel_definition(
        self, definition: Mapping[str, Any], channel: MeasurementChannel,
        *, existing_channels: Mapping[str, MeasurementChannel], network: Network | None = None,
    ) -> None:
        """Validate PT/CVT voltage source, terminal, engineering and producer identity."""
        source_type = str(getattr(channel.source, "element_type", type(channel.source).__name__)).strip().upper()
        roles = {"PT": {"secondary_a", "secondary_b"}, "CVT": {"X1", "X2"}}
        reference = channel.source_terminal
        if source_type not in roles or not isinstance(reference, EndpointReference):
            raise ValueError("Voltage channel source must be an authoritative PT/CVT terminal.")
        return_reference = channel.secondary_terminal
        if not isinstance(return_reference, EndpointReference):
            raise ValueError("PT/CVT voltage channel must retain its complementary return terminal.")
        if return_reference.equipment_type != reference.equipment_type or return_reference.equipment_id != reference.equipment_id:
            raise ValueError("PT/CVT voltage input pair must belong to one physical instrument.")
        if {reference.terminal_role, return_reference.terminal_role} != roles[source_type]:
            raise ValueError("PT/CVT voltage channel must retain both complementary secondary terminals.")
        if reference.terminal_role not in roles[source_type] or reference.equipment_id != getattr(channel.source, "id", None):
            raise ValueError("PT/CVT voltage channel must identify its own physical secondary terminal.")
        if channel.signal_type is not MeasurementSignalType.VOLTAGE:
            raise ValueError("PT/CVT secondary channels must expose VOLTAGE.")
        if channel.phase is MeasurementPhase.NONE:
            raise ValueError("PT/CVT voltage channels require an explicit phase or sequence designation.")
        active_network = network if network is not None else self._network
        if not isinstance(active_network, Network):
            raise RuntimeError("PT/CVT voltage channel validation requires the candidate or active canonical Network.")
        # PT/CVT secondary terminals are measurement interfaces, not SimpleWire
        # endpoints. Require committed, distinct primary phase-domain conductors.
        association = VoltageInstrumentMeasurementAssociationResolver(active_network).resolve(channel.source)
        if not association.in_service:
            raise ValueError(f"{source_type} {channel.source.id!r} is out of service; it cannot publish an active voltage measurement channel.")
        _validate_voltage_phase_binding(association, channel.phase)
        if not isinstance(channel.unit, str) or channel.unit.strip().upper() not in {"V", "KV"}:
            raise ValueError("PT/CVT voltage channel unit must be V or kV.")
        if "phase" not in definition:
            raise ValueError("PT/CVT voltage channels require an explicit phase setting.")
        if self._normalize_optional_id(definition.get("producer_id")) is None:
            raise ValueError("PT/CVT voltage channels require an explicit producer_id.")
        timestamp_domain = definition.get("timestamp_domain")
        if not isinstance(timestamp_domain, str) or not timestamp_domain.strip() or timestamp_domain != timestamp_domain.strip():
            raise ValueError("PT/CVT voltage channels require an explicit timestamp_domain.")
        if self._clock_domain is None or timestamp_domain != self._clock_domain:
            raise ValueError("PT/CVT timestamp_domain must match the trusted Application clock domain.")
        for field in ("scale", "polarity", "stale_after"):
            if field not in definition:
                raise ValueError(f"PT/CVT voltage channels require explicit {field}.")
        nominal, scale, polarity, stale = map(float, (
            channel.nominal_value, channel.scale, channel.polarity, channel.stale_after
        ))
        if not math.isfinite(nominal) or nominal <= 0 or not math.isfinite(scale) or scale <= 0:
            raise ValueError("PT/CVT nominal voltage and scale must be finite and positive.")
        if polarity not in (-1.0, 1.0) or not math.isfinite(stale) or stale <= 0:
            raise ValueError("PT/CVT polarity must be +/-1 and stale_after must be finite and positive.")
        for existing_id, existing in existing_channels.items():
            old_ref = existing.source_terminal
            old_return_ref = existing.secondary_terminal
            old_type = str(getattr(existing.source, "element_type", type(existing.source).__name__)).strip().upper()
            same_instrument = (
                old_type == source_type
                and getattr(existing.source, "id", None) == channel.source.id
            )
            same_physical_pair = (
                isinstance(old_ref, EndpointReference)
                and isinstance(old_return_ref, EndpointReference)
                and {old_ref.terminal_role, old_return_ref.terminal_role}
                == {reference.terminal_role, return_reference.terminal_role}
            )
            if existing_id != channel.id and same_instrument and same_physical_pair:
                raise ValueError(
                    f"{source_type} secondary pair {channel.source.id}:"
                    f"{reference.terminal_role}/{return_reference.terminal_role} "
                    f"already has channel {existing_id!r}."
                )

    @staticmethod
    def _is_voltage_instrument_channel(channel: MeasurementChannel) -> bool:
        source_type = str(
            getattr(channel.source, "element_type", type(channel.source).__name__)
        ).strip().upper()
        return source_type in {"PT", "CVT"}

    def _validate_live_voltage_source(self, channel: MeasurementChannel) -> None:
        """Revalidate canonical PT/CVT identity, service state and phase at ingress.

        This intentionally does not compare topology revision numbers: unrelated
        network edits must not invalidate a channel. The resolver instead proves
        that the current canonical instrument still has a valid primary
        association and that the configured voltage phase still matches it.
        """
        network = self._network
        if not isinstance(network, Network):
            raise PermissionError("PT/CVT voltage sample has no active canonical Network.")
        source = network.get_by_identity(channel.source_id)
        if source is None or source is not channel.source:
            raise PermissionError(
                "PT/CVT voltage sample source is no longer the canonical instrument in the active Network."
            )
        source_type = str(
            getattr(source, "element_type", type(source).__name__)
        ).strip().upper()
        if source_type not in {"PT", "CVT"}:
            raise PermissionError("PT/CVT voltage sample source has changed equipment type.")
        association = VoltageInstrumentMeasurementAssociationResolver(network).resolve(source)
        if not association.in_service:
            raise PermissionError(
                f"{source_type} {channel.source_id!r} is out of service; available voltage samples are rejected."
            )
        _validate_voltage_phase_binding(association, channel.phase)
        expected_roles = (
            {"secondary_a", "secondary_b"} if source_type == "PT" else {"X1", "X2"}
        )
        primary_reference = channel.source_terminal
        return_reference = channel.secondary_terminal
        if (
            not isinstance(primary_reference, EndpointReference)
            or not isinstance(return_reference, EndpointReference)
            or primary_reference.equipment_id != channel.source_id
            or return_reference.equipment_id != channel.source_id
            or primary_reference.equipment_type != return_reference.equipment_type
            or {primary_reference.terminal_role, return_reference.terminal_role} != expected_roles
        ):
            raise PermissionError(
                "PT/CVT voltage sample channel no longer identifies the canonical complementary secondary pair."
            )

    def _build_ct_channel(self, definition: Mapping[str, Any]) -> MeasurementChannel:
        if not isinstance(definition, Mapping):
            raise TypeError("Measurement channel definition must be a mapping.")
        if self._context is None or self._network is None or self._project_id != self._context.project_id:
            raise RuntimeError("CT channel authoring requires an active project and Network.")
        channel_id = self._normalize_id(definition.get("channel_id", definition.get("id")))
        source_id = self._normalize_id(definition.get("source", definition.get("source_id")))
        terminal_data = definition.get("source_terminal", definition.get("source_terminal_reference"))
        if not isinstance(terminal_data, Mapping):
            raise ValueError("CT channel authoring requires an explicit source_terminal mapping.")
        reference = self._endpoint_reference(terminal_data)
        if reference.terminal_role not in {"S1", "S2"}:
            raise ValueError("CT measurement channels must originate from physical secondary terminal S1 or S2.")
        if getattr(reference.equipment_type, "value", None) != "ct":
            raise ValueError("CT secondary measurement channels require a CURRENT_TRANSFORMER terminal reference.")
        source = self._network.get_by_identity(source_id)
        if not isinstance(source, CurrentTransformer):
            raise ValueError(f"Measurement source {source_id!r} is not an authoritative CurrentTransformer.")
        if reference.equipment_id != source_id:
            raise ValueError("CT source equipment identity does not match source_terminal equipment identity.")
        signal_type = self._enum_value(MeasurementSignalType, definition.get("signal_type"), "signal_type")
        if signal_type is not MeasurementSignalType.CURRENT:
            raise ValueError("CT secondary channels must expose a CURRENT signal.")
        producer_id = self._normalize_optional_id(definition.get("producer_id"))
        if producer_id is None:
            raise ValueError("CT secondary channels require an explicit producer_id; no producer is inferred.")
        channel = self._provision_definition(self._context, self._network, definition)
        self._validate_ct_channel_definition(
            definition, channel, existing_channels=self._channels
        )
        channel.reset(
            0.0, quality=MeasurementQuality.UNKNOWN, available=False,
            timestamp=None, sample_sequence=None,
        )
        channel.producer_id = producer_id
        channel._bind_sample_update_authority(self._sample_update_authority)
        return channel

    def _validate_ct_channel_definition(
        self,
        definition: Mapping[str, Any],
        channel: MeasurementChannel,
        *,
        existing_channels: Mapping[str, MeasurementChannel],
    ) -> None:
        """Apply one CT secondary-channel contract during authoring and restore."""
        if not isinstance(definition, Mapping):
            raise TypeError("CT channel definition must be a mapping.")
        if not isinstance(channel.source, CurrentTransformer):
            raise TypeError("CT channel validation requires an authoritative CurrentTransformer.")
        reference = channel.source_terminal
        if not isinstance(reference, EndpointReference) or reference.terminal_role not in {"S1", "S2"}:
            raise ValueError("CT measurement channels must originate from physical secondary terminal S1 or S2.")
        if channel.signal_type is not MeasurementSignalType.CURRENT:
            raise ValueError("CT secondary channels must expose a CURRENT signal.")
        if channel.phase not in {MeasurementPhase.A, MeasurementPhase.B, MeasurementPhase.C, MeasurementPhase.N}:
            raise ValueError("CT secondary channel phase must be A, B, C or N; NONE/sequence phases are not valid for an individual CT secondary.")
        if self._normalize_optional_id(definition.get("producer_id")) is None:
            raise ValueError("CT secondary channels require an explicit producer_id; no producer is inferred.")
        timestamp_domain = definition.get("timestamp_domain")
        if (
            not isinstance(timestamp_domain, str)
            or not timestamp_domain.strip()
            or timestamp_domain != timestamp_domain.strip()
        ):
            raise ValueError("CT secondary channels require an explicit canonical timestamp_domain.")
        if self._clock_domain is None or not self._clock_domain.strip():
            raise ValueError("CT channel authoring requires a configured trusted Application clock domain.")
        if timestamp_domain != self._clock_domain:
            raise ValueError("CT channel timestamp_domain must match the configured trusted Application clock domain.")
        if "phase" not in definition:
            raise ValueError("CT secondary channels require an explicit phase setting.")
        if not isinstance(definition.get("unit"), str) or definition["unit"].strip().upper() != "A":
            raise ValueError("CT secondary current channel unit must be 'A'.")
        for field in ("scale", "polarity", "stale_after"):
            if field not in definition:
                raise ValueError(f"CT secondary channels require an explicit {field} setting.")
        try:
            nominal_value = float(channel.nominal_value)
            scale = float(channel.scale)
            polarity = float(channel.polarity)
            stale_after = float(channel.stale_after)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("CT nominal_value, scale, polarity and stale_after must be numeric.") from exc
        if not math.isfinite(nominal_value) or nominal_value <= 0.0:
            raise ValueError("CT secondary nominal_value must be finite and positive (normally 1 A or 5 A).")
        if not math.isfinite(scale) or scale <= 0.0:
            raise ValueError("CT channel scale must be finite and positive.")
        if polarity not in (-1.0, 1.0):
            raise ValueError("CT channel polarity must be +1.0 or -1.0.")
        if not math.isfinite(stale_after) or stale_after <= 0.0:
            raise ValueError("CT channel stale_after must be a finite positive duration.")
        for existing_id, existing in existing_channels.items():
            existing_reference = existing.source_terminal
            if (
                existing_id != channel.id
                and isinstance(existing.source, CurrentTransformer)
                and getattr(existing.source, "id", None) == channel.source.id
                and isinstance(existing_reference, EndpointReference)
                and existing_reference.terminal_role == reference.terminal_role
            ):
                raise ValueError(
                    f"CT secondary terminal {channel.source.id}:{reference.terminal_role} "
                    f"already has measurement channel {existing_id!r}."
                )

    def create_channel(
        self, *, definition: Mapping[str, Any], transaction: Transaction,
    ) -> ApplicationResult[str]:
        """Author one explicitly configured CT or PT/CVT secondary channel transactionally."""
        self._require_transaction(transaction)
        with self._execution_lock:
            channel = self._build_configured_channel(definition)
            if channel.id in self._channels:
                raise ValueError(f"Measurement channel already exists: {channel.id}")
            previous = self._channels
            next_channels = dict(previous)
            next_channels[channel.id] = channel
            transaction.record_undo(lambda previous=previous: self._restore_channels(previous))
            self._channels = next_channels
            return ApplicationResult.success_result(
                value=channel.id,
                message=f"CT secondary measurement channel created: {channel.id}",
                metadata={"channel_id": channel.id, "source_id": channel.source_id,
                          "terminal_role": channel.source_terminal.terminal_role},
            )

    def create_temperature_channel(
        self, *, definition: Mapping[str, Any], transaction: Transaction,
    ) -> ApplicationResult[str]:
        """Author a temperature engineering channel from an explicit source terminal."""
        self._require_transaction(transaction)
        with self._execution_lock:
            channel = self._build_temperature_channel(definition)
            if channel.id in self._channels:
                raise ValueError(f"Measurement channel already exists: {channel.id}")
            previous = self._channels
            next_channels = dict(previous)
            next_channels[channel.id] = channel
            transaction.record_undo(lambda previous=previous: self._restore_channels(previous))
            self._channels = next_channels
            return ApplicationResult.success_result(
                value=channel.id,
                message=f"Temperature measurement channel created: {channel.id}",
                metadata={"channel_id": channel.id, "source_id": channel.source_id,
                          "terminal_role": channel.source_terminal.terminal_role},
            )

    def _build_temperature_channel(self, definition: Mapping[str, Any]) -> MeasurementChannel:
        if not isinstance(definition, Mapping):
            raise TypeError("Temperature channel definition must be a mapping.")
        if self._context is None or self._network is None or self._project_id != self._context.project_id:
            raise RuntimeError("Temperature channel authoring requires an active project and Network.")
        channel = self._provision_definition(self._context, self._network, definition)
        self._validate_temperature_channel_definition(definition, channel)
        producer_id = self._normalize_optional_id(definition.get("producer_id"))
        channel.producer_id = producer_id
        channel.reset(0.0, quality=MeasurementQuality.UNKNOWN, available=False,
                      timestamp=None, sample_sequence=None)
        channel._bind_sample_update_authority(self._sample_update_authority)
        return channel

    def _validate_temperature_channel_definition(
        self, definition: Mapping[str, Any], channel: MeasurementChannel
    ) -> None:
        if channel.signal_type is not MeasurementSignalType.TEMPERATURE:
            raise ValueError("Temperature measurement channels must expose TEMPERATURE.")
        if channel.phase is not MeasurementPhase.NONE:
            raise ValueError("Temperature measurement channels must use phase NONE.")
        if not channel.unit:
            raise ValueError("Temperature measurement channels require an explicit engineering unit.")
        producer_id = self._normalize_optional_id(definition.get("producer_id"))
        if producer_id is None:
            raise ValueError("Temperature measurement channels require an explicit producer_id.")
        timestamp_domain = definition.get("timestamp_domain")
        if not isinstance(timestamp_domain, str) or not timestamp_domain.strip() or timestamp_domain != timestamp_domain.strip():
            raise ValueError("Temperature measurement channels require an explicit canonical timestamp_domain.")
        if self._clock_domain is None or timestamp_domain != self._clock_domain:
            raise ValueError("Temperature channel timestamp_domain must match the trusted Application clock domain.")
        if "scale" not in definition or "polarity" not in definition or "stale_after" not in definition:
            raise ValueError("Temperature channels require explicit scale, polarity and stale_after settings.")
        if not math.isfinite(float(channel.scale)) or float(channel.scale) <= 0.0:
            raise ValueError("Temperature channel scale must be finite and positive.")
        if float(channel.polarity) not in (-1.0, 1.0):
            raise ValueError("Temperature channel polarity must be +1.0 or -1.0.")
        if channel.stale_after is None or not math.isfinite(float(channel.stale_after)) or float(channel.stale_after) <= 0.0:
            raise ValueError("Temperature channel stale_after must be finite and positive.")
        if not math.isfinite(float(channel.nominal_value)):
            raise ValueError("Temperature channel nominal_value must be finite.")

    def update_channel(
        self, *, channel_id: str, definition: Mapping[str, Any], transaction: Transaction,
    ) -> ApplicationResult[str]:
        """Replace an unbound CT channel definition without mutating a sealed channel."""
        self._require_transaction(transaction)
        normalized_id = self._normalize_id(channel_id)
        with self._execution_lock:
            previous_channel = self.require(normalized_id)
            self._ensure_channel_unbound(normalized_id)
            if isinstance(getattr(previous_channel, "source_reference", None), MeasurementSourceReference):
                raise ValueError(
                    "Physical-source channel definitions are project-instrumentation-owned; "
                    "replace the source installation through the project activation workflow."
                )
            if not isinstance(definition, Mapping):
                raise TypeError("Measurement channel definition must be a mapping.")
            supplied_id = definition.get("channel_id", definition.get("id", normalized_id))
            if supplied_id is not None and self._normalize_id(supplied_id) != normalized_id:
                raise ValueError("Updating a measurement channel cannot change its identity.")
            supplied_producer = self._normalize_optional_id(
                definition.get("producer_id", previous_channel.producer_id)
            )
            if supplied_producer != previous_channel.producer_id:
                raise ValueError(
                    "Measurement producer identity is immutable after channel activation; "
                    "create a new channel through an explicit producer rebind workflow."
                )
            candidate_data = self._serialize_channel(previous_channel)
            candidate_data.update(dict(definition))
            candidate_data["producer_id"] = previous_channel.producer_id
            candidate_data["channel_id"] = normalized_id
            channel = self._build_configured_channel(candidate_data)
            previous = self._channels
            next_channels = dict(previous)
            next_channels[normalized_id] = channel
            transaction.record_undo(lambda previous=previous: self._restore_channels(previous))
            self._channels = next_channels
            return ApplicationResult.success_result(
                value=channel.id,
                message=f"CT secondary measurement channel updated: {normalized_id}",
                metadata={
                    "channel_id": normalized_id,
                    "source_id": channel.source_id,
                    "terminal_role": channel.source_terminal.terminal_role,
                    "previous_source_id": previous_channel.source_id,
                    "previous_terminal_role": previous_channel.source_terminal.terminal_role,
                },
            )

    def delete_channel(
        self, *, channel_id: str, transaction: Transaction,
    ) -> ApplicationResult[str]:
        """Delete an unbound CT channel; references must be explicitly unbound first."""
        self._require_transaction(transaction)
        normalized_id = self._normalize_id(channel_id)
        with self._execution_lock:
            channel = self.require(normalized_id)
            self._ensure_channel_unbound(normalized_id)
            previous = self._channels
            next_channels = dict(previous)
            del next_channels[normalized_id]
            transaction.record_undo(lambda previous=previous: self._restore_channels(previous))
            self._channels = next_channels
            return ApplicationResult.success_result(
                value=channel.id,
                message=f"CT secondary measurement channel deleted: {normalized_id}",
                metadata={
                    "channel_id": normalized_id,
                    "source_id": channel.source_id,
                    "terminal_role": getattr(
                        getattr(channel, "source_terminal", None), "terminal_role", None
                    ),
                },
            )

    @staticmethod
    def _require_transaction(transaction: Transaction) -> None:
        if not isinstance(transaction, Transaction) or not transaction.active:
            raise TypeError("Measurement channel authoring requires an active Application Transaction.")

    def _restore_channels(self, channels: dict[str, MeasurementChannel]) -> None:
        with self._execution_lock:
            self._channels = channels

    def _ensure_channel_unbound(self, channel_id: str) -> None:
        validator = self._channel_usage_validator
        if validator is None:
            raise RuntimeError(
                "Protection/Control channel-reference validation is not configured; editing or deleting a channel is denied."
            )
        if validator(channel_id):
            raise ValueError(
                f"Measurement channel {channel_id!r} is still referenced by Protection or Control configuration; "
                "unbind every consumer before editing or deleting it."
            )


    def _build_configured_channel(self, definition: Mapping[str, Any]) -> MeasurementChannel:
        """Build only explicitly configured CT-current or PT/CVT-voltage channels."""
        terminal_data = definition.get("source_terminal", definition.get("source_terminal_reference"))
        if not isinstance(terminal_data, Mapping):
            raise ValueError("Measurement channel authoring requires an explicit source_terminal mapping.")
        equipment_type = str(terminal_data.get("equipment_type", "")).strip().lower()
        if equipment_type == "ct":
            return self._build_ct_channel(definition)
        if equipment_type in {"pt", "cvt"}:
            return self._build_voltage_channel(definition)
        raise ValueError("Only explicit CT, PT or CVT secondary channel sources are supported.")

    def _build_voltage_channel(self, definition: Mapping[str, Any]) -> MeasurementChannel:
        """Build a PT/CVT voltage channel from an explicitly selected secondary terminal."""
        if not isinstance(definition, Mapping):
            raise TypeError("Voltage measurement channel definition must be a mapping.")
        if self._context is None or self._network is None or self._project_id != self._context.project_id:
            raise RuntimeError("PT/CVT voltage channel authoring requires an active project and Network.")
        channel_id = self._normalize_id(definition.get("channel_id", definition.get("id")))
        source_id = self._normalize_id(definition.get("source", definition.get("source_id")))
        terminal_data = definition.get("source_terminal", definition.get("source_terminal_reference"))
        if not isinstance(terminal_data, Mapping):
            raise ValueError("PT/CVT voltage channel authoring requires an explicit source_terminal mapping.")
        reference = self._endpoint_reference(terminal_data)
        source_type = str(getattr(reference.equipment_type, "value", "")).strip().upper()
        roles = {"PT": {"secondary_a", "secondary_b"}, "CVT": {"X1", "X2"}}
        if source_type not in roles or reference.terminal_role not in roles[source_type]:
            raise ValueError("Voltage channels must reference PT secondary_a/secondary_b or CVT X1/X2.")
        if reference.equipment_id != source_id:
            raise ValueError("PT/CVT source identity does not match source_terminal identity.")
        source = self._network.get_by_identity(source_id)
        actual_type = str(getattr(source, "element_type", type(source).__name__)).strip().upper()
        if actual_type != source_type:
            raise ValueError(f"Measurement source {source_id!r} is not the referenced {source_type}.")
        producer_id = self._normalize_optional_id(definition.get("producer_id"))
        if producer_id is None:
            raise ValueError("PT/CVT voltage channels require an explicit producer_id.")
        channel = self._provision_definition(self._context, self._network, definition)
        self._validate_voltage_channel_definition(definition, channel, existing_channels=self._channels)
        channel.reset(0.0, quality=MeasurementQuality.UNKNOWN, available=False, timestamp=None, sample_sequence=None)
        channel.producer_id = producer_id
        channel._bind_sample_update_authority(self._sample_update_authority)
        return channel

    def _validate_voltage_channel_definition(
        self, definition: Mapping[str, Any], channel: MeasurementChannel,
        *, existing_channels: Mapping[str, MeasurementChannel],
    ) -> None:
        """Validate PT/CVT voltage source, terminal, engineering and producer identity."""
        source_type = str(getattr(channel.source, "element_type", type(channel.source).__name__)).strip().upper()
        roles = {"PT": {"secondary_a", "secondary_b"}, "CVT": {"X1", "X2"}}
        reference = channel.source_terminal
        if source_type not in roles or not isinstance(reference, EndpointReference):
            raise ValueError("Voltage channel source must be an authoritative PT/CVT terminal.")
        if reference.terminal_role not in roles[source_type] or reference.equipment_id != getattr(channel.source, "id", None):
            raise ValueError("PT/CVT voltage channel must identify its own physical secondary terminal.")
        if channel.signal_type is not MeasurementSignalType.VOLTAGE:
            raise ValueError("PT/CVT secondary channels must expose VOLTAGE.")
        if channel.phase is MeasurementPhase.NONE:
            raise ValueError("PT/CVT voltage channels require an explicit phase or sequence designation.")
        if not isinstance(channel.unit, str) or channel.unit.strip().upper() not in {"V", "KV"}:
            raise ValueError("PT/CVT voltage channel unit must be V or kV.")
        if "phase" not in definition:
            raise ValueError("PT/CVT voltage channels require an explicit phase setting.")
        if self._normalize_optional_id(definition.get("producer_id")) is None:
            raise ValueError("PT/CVT voltage channels require an explicit producer_id.")
        timestamp_domain = definition.get("timestamp_domain")
        if not isinstance(timestamp_domain, str) or not timestamp_domain.strip() or timestamp_domain != timestamp_domain.strip():
            raise ValueError("PT/CVT voltage channels require an explicit timestamp_domain.")
        if self._clock_domain is None or timestamp_domain != self._clock_domain:
            raise ValueError("PT/CVT timestamp_domain must match the trusted Application clock domain.")
        for field in ("scale", "polarity", "stale_after"):
            if field not in definition:
                raise ValueError(f"PT/CVT voltage channels require explicit {field}.")
        nominal, scale, polarity, stale = map(float, (
            channel.nominal_value, channel.scale, channel.polarity, channel.stale_after
        ))
        if not math.isfinite(nominal) or nominal <= 0 or not math.isfinite(scale) or scale <= 0:
            raise ValueError("PT/CVT nominal voltage and scale must be finite and positive.")
        if polarity not in (-1.0, 1.0) or not math.isfinite(stale) or stale <= 0:
            raise ValueError("PT/CVT polarity must be +/-1 and stale_after must be finite and positive.")
        for existing_id, existing in existing_channels.items():
            old_ref = existing.source_terminal
            old_type = str(getattr(existing.source, "element_type", type(existing.source).__name__)).strip().upper()
            if (existing_id != channel.id and old_type == source_type
                    and getattr(existing.source, "id", None) == channel.source.id
                    and isinstance(old_ref, EndpointReference)
                    and old_ref.terminal_role == reference.terminal_role):
                raise ValueError(f"{source_type} secondary terminal {channel.source.id}:{reference.terminal_role} already has channel {existing_id!r}.")

    def _build_ct_channel(self, definition: Mapping[str, Any]) -> MeasurementChannel:
        if not isinstance(definition, Mapping):
            raise TypeError("Measurement channel definition must be a mapping.")
        if self._context is None or self._network is None or self._project_id != self._context.project_id:
            raise RuntimeError("CT channel authoring requires an active project and Network.")
        channel_id = self._normalize_id(definition.get("channel_id", definition.get("id")))
        source_id = self._normalize_id(definition.get("source", definition.get("source_id")))
        terminal_data = definition.get("source_terminal", definition.get("source_terminal_reference"))
        if not isinstance(terminal_data, Mapping):
            raise ValueError("CT channel authoring requires an explicit source_terminal mapping.")
        reference = self._endpoint_reference(terminal_data)
        if reference.terminal_role not in {"S1", "S2"}:
            raise ValueError("CT measurement channels must originate from physical secondary terminal S1 or S2.")
        if getattr(reference.equipment_type, "value", None) != "ct":
            raise ValueError("CT secondary measurement channels require a CURRENT_TRANSFORMER terminal reference.")
        source = self._network.get_by_identity(source_id)
        if not isinstance(source, CurrentTransformer):
            raise ValueError(f"Measurement source {source_id!r} is not an authoritative CurrentTransformer.")
        if reference.equipment_id != source_id:
            raise ValueError("CT source equipment identity does not match source_terminal equipment identity.")
        signal_type = self._enum_value(MeasurementSignalType, definition.get("signal_type"), "signal_type")
        if signal_type is not MeasurementSignalType.CURRENT:
            raise ValueError("CT secondary channels must expose a CURRENT signal.")
        producer_id = self._normalize_optional_id(definition.get("producer_id"))
        if producer_id is None:
            raise ValueError("CT secondary channels require an explicit producer_id; no producer is inferred.")
        channel = self._provision_definition(self._context, self._network, definition)
        self._validate_ct_channel_definition(
            definition, channel, existing_channels=self._channels
        )
        channel.reset(
            0.0, quality=MeasurementQuality.UNKNOWN, available=False,
            timestamp=None, sample_sequence=None,
        )
        channel.producer_id = producer_id
        channel._bind_sample_update_authority(self._sample_update_authority)
        return channel

    def _validate_ct_channel_definition(
        self,
        definition: Mapping[str, Any],
        channel: MeasurementChannel,
        *,
        existing_channels: Mapping[str, MeasurementChannel],
    ) -> None:
        """Apply one CT secondary-channel contract during authoring and restore."""
        if not isinstance(definition, Mapping):
            raise TypeError("CT channel definition must be a mapping.")
        if not isinstance(channel.source, CurrentTransformer):
            raise TypeError("CT channel validation requires an authoritative CurrentTransformer.")
        reference = channel.source_terminal
        if not isinstance(reference, EndpointReference) or reference.terminal_role not in {"S1", "S2"}:
            raise ValueError("CT measurement channels must originate from physical secondary terminal S1 or S2.")
        if channel.signal_type is not MeasurementSignalType.CURRENT:
            raise ValueError("CT secondary channels must expose a CURRENT signal.")
        if channel.phase not in {MeasurementPhase.A, MeasurementPhase.B, MeasurementPhase.C, MeasurementPhase.N}:
            raise ValueError("CT secondary channel phase must be A, B, C or N; NONE/sequence phases are not valid for an individual CT secondary.")
        if self._normalize_optional_id(definition.get("producer_id")) is None:
            raise ValueError("CT secondary channels require an explicit producer_id; no producer is inferred.")
        timestamp_domain = definition.get("timestamp_domain")
        if (
            not isinstance(timestamp_domain, str)
            or not timestamp_domain.strip()
            or timestamp_domain != timestamp_domain.strip()
        ):
            raise ValueError("CT secondary channels require an explicit canonical timestamp_domain.")
        if self._clock_domain is None or not self._clock_domain.strip():
            raise ValueError("CT channel authoring requires a configured trusted Application clock domain.")
        if timestamp_domain != self._clock_domain:
            raise ValueError("CT channel timestamp_domain must match the configured trusted Application clock domain.")
        if "phase" not in definition:
            raise ValueError("CT secondary channels require an explicit phase setting.")
        if not isinstance(definition.get("unit"), str) or definition["unit"].strip().upper() != "A":
            raise ValueError("CT secondary current channel unit must be 'A'.")
        for field in ("scale", "polarity", "stale_after"):
            if field not in definition:
                raise ValueError(f"CT secondary channels require an explicit {field} setting.")
        try:
            nominal_value = float(channel.nominal_value)
            scale = float(channel.scale)
            polarity = float(channel.polarity)
            stale_after = float(channel.stale_after)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("CT nominal_value, scale, polarity and stale_after must be numeric.") from exc
        if not math.isfinite(nominal_value) or nominal_value <= 0.0:
            raise ValueError("CT secondary nominal_value must be finite and positive (normally 1 A or 5 A).")
        if not math.isfinite(scale) or scale <= 0.0:
            raise ValueError("CT channel scale must be finite and positive.")
        if polarity not in (-1.0, 1.0):
            raise ValueError("CT channel polarity must be +1.0 or -1.0.")
        if not math.isfinite(stale_after) or stale_after <= 0.0:
            raise ValueError("CT channel stale_after must be a finite positive duration.")
        for existing_id, existing in existing_channels.items():
            existing_reference = existing.source_terminal
            if (
                existing_id != channel.id
                and isinstance(existing.source, CurrentTransformer)
                and getattr(existing.source, "id", None) == channel.source.id
                and isinstance(existing_reference, EndpointReference)
                and existing_reference.terminal_role == reference.terminal_role
            ):
                raise ValueError(
                    f"CT secondary terminal {channel.source.id}:{reference.terminal_role} "
                    f"already has measurement channel {existing_id!r}."
                )

    def _provision_definition(
        self,
        context: Any,
        network: Network,
        definition: Mapping[str, Any],
        *,
        instrumentation: ProjectInstrumentationCollection | None = None,
    ) -> MeasurementChannel:
        if not isinstance(definition, Mapping):
            raise TypeError("Measurement channel definition must be a mapping.")
        channel_id = self._normalize_id(definition.get("channel_id", definition.get("id")))
        physical_reference_data = definition.get("source_reference")
        if physical_reference_data is not None:
            if definition.get("source_terminal") is not None or definition.get("source_terminal_reference") is not None:
                raise ValueError("A physical source channel cannot also declare an electrical source terminal.")
            supplied_source_id = definition.get("source", definition.get("source_id"))
            if supplied_source_id is not None and self._normalize_id(supplied_source_id) != MeasurementSourceReference.from_mapping(physical_reference_data).source_id:
                raise ValueError("Physical source ID conflicts with the canonical source_reference.")
            if not isinstance(instrumentation, ProjectInstrumentationCollection):
                raise ValueError("Physical source channel provisioning requires the candidate project instrumentation collection.")
            reference = MeasurementSourceReference.from_mapping(physical_reference_data)
            source = instrumentation.source(reference.source_id)
            installation_id = self._normalize_id(definition.get("source_installation_id"))
            matches = [
                item for item in instrumentation.installations
                if item.installation_id == installation_id
            ]
            if len(matches) != 1:
                raise ValueError(f"Physical source installation {installation_id!r} is not uniquely registered in this project.")
            installation = matches[0]
            if (
                installation.source_id != reference.source_id
                or installation.interface_id != reference.interface_id
            ):
                raise ValueError("Physical source installation does not match the configured source interface.")
            interface = source.interface(reference.interface_id)
            if interface.signal_kind == "analog":
                if interface.quantity.endswith("_temperature"):
                    signal_type = MeasurementSignalType.TEMPERATURE
                else:
                    signal_type = {
                        "current": MeasurementSignalType.CURRENT,
                        "voltage": MeasurementSignalType.VOLTAGE,
                        "frequency": MeasurementSignalType.FREQUENCY,
                        "phase_angle": MeasurementSignalType.PHASE_ANGLE,
                        "power": MeasurementSignalType.POWER,
                        "impedance": MeasurementSignalType.IMPEDANCE,
                    }.get(interface.quantity, MeasurementSignalType.CUSTOM)
            elif interface.signal_kind == "digital":
                if interface.quantity.endswith("_temperature") or interface.quantity in {
                    "current", "voltage", "frequency", "phase_angle", "power", "impedance"
                }:
                    raise ValueError("Digital physical interfaces cannot declare continuous analog quantities.")
                signal_type = MeasurementSignalType.DIGITAL
            else:
                # Counter and diagnostic outputs have no dedicated Core
                # scalar signal classification; preserve them as CUSTOM
                # without pretending they are analog or digital states.
                signal_type = MeasurementSignalType.CUSTOM
            if "signal_type" in definition:
                declared_signal = self._enum_value(
                    MeasurementSignalType, definition["signal_type"], "signal_type"
                )
                if declared_signal is not signal_type:
                    raise ValueError("Configured signal_type conflicts with the physical source interface quantity.")
            producer_id = self._normalize_optional_id(definition.get("producer_id"))
            if producer_id is None:
                raise ValueError("Physical sensor channels require an explicit producer_id.")
            timestamp_domain = definition.get("timestamp_domain")
            if (
                not isinstance(timestamp_domain, str)
                or not timestamp_domain.strip()
                or timestamp_domain != timestamp_domain.strip()
            ):
                raise ValueError("Physical sensor channels require an explicit canonical timestamp_domain.")
            if (
                not isinstance(self._clock_domain, str)
                or not self._clock_domain.strip()
                or timestamp_domain != self._clock_domain
            ):
                raise ValueError("Physical sensor timestamp_domain must match the configured trusted Application clock domain.")
            if "stale_after" not in definition:
                raise ValueError("Physical sensor channels require an explicit stale_after duration.")
            try:
                stale_after = float(definition["stale_after"])
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("Physical sensor stale_after must be numeric.") from exc
            if not math.isfinite(stale_after) or stale_after <= 0:
                raise ValueError("Physical sensor stale_after must be finite and positive.")
            phase = self._enum_value(
                MeasurementPhase,
                definition.get("phase", interface.phase or MeasurementPhase.NONE.value),
                "phase",
            )
            if interface.phase is not None and phase.value != interface.phase.upper():
                raise ValueError("Configured channel phase conflicts with the physical source interface.")
            return MeasurementProvisioning.provision_physical_source_channel(
                source=source,
                source_reference=reference,
                source_installation_id=installation_id,
                channel_id=channel_id,
                signal_type=signal_type,
                name=str(definition.get("name", "")),
                phase=phase,
                unit=interface.unit,
                nominal_value=float(definition.get("nominal_value", 0.0)),
                scale=float(definition.get("scale", 1.0)),
                polarity=float(definition.get("polarity", 1.0)),
                timestamp_domain=timestamp_domain,
                stale_after=stale_after,
                available=False,
                quality=MeasurementQuality.UNKNOWN,
            )
        source_id = self._normalize_id(definition.get("source", definition.get("source_id")))
        terminal_data = definition.get("source_terminal", definition.get("source_terminal_reference"))
        if not isinstance(terminal_data, Mapping):
            raise ValueError(f"MeasurementChannel '{channel_id}' requires a source_terminal EndpointReference mapping.")
        reference = self._endpoint_reference(terminal_data)
        source = network.get_by_identity(source_id)
        if getattr(source, "id", None) != source_id:
            raise ValueError(f"Measurement source '{source_id}' could not be resolved.")
        signal_type = self._enum_value(MeasurementSignalType, definition.get("signal_type"), "signal_type")
        phase = self._enum_value(MeasurementPhase, definition.get("phase", MeasurementPhase.NONE.value), "phase")
        terminal = resolve_terminal_reference(context, reference)
        secondary_data = definition.get("secondary_terminal")
        secondary_reference = None
        secondary_terminal = None
        source_type = str(
            getattr(source, "element_type", type(source).__name__)
        ).strip().upper()
        if secondary_data is None and signal_type is MeasurementSignalType.VOLTAGE and source_type in {"PT", "CVT"}:
            # Migrate legacy persisted voltage-channel definitions that stored
            # only the selected secondary terminal. The complementary terminal
            # is deterministic from the canonical PT/CVT winding contract;
            # new interactive authoring still requires both references in
            # _build_voltage_channel before it reaches this restoration path.
            complementary_roles = {
                "PT": {"secondary_a": "secondary_b", "secondary_b": "secondary_a"},
                "CVT": {"X1": "X2", "X2": "X1"},
            }
            expected_equipment_type = EquipmentType.PT if source_type == "PT" else EquipmentType.CVT
            if reference.equipment_type is not expected_equipment_type:
                raise ValueError(
                    f"Legacy {source_type} voltage channel source_terminal has the wrong equipment type."
                )
            complementary_role = complementary_roles[source_type].get(reference.terminal_role)
            if complementary_role is None:
                raise ValueError(
                    f"Legacy {source_type} voltage channel has an unsupported secondary terminal role: "
                    f"{reference.terminal_role!r}."
                )
            secondary_reference = EndpointReference.terminal(
                equipment_type=expected_equipment_type,
                equipment_id=source_id,
                terminal_role=complementary_role,
            )
            secondary_terminal = resolve_terminal_reference(context, secondary_reference)
        elif secondary_data is not None:
            if not isinstance(secondary_data, Mapping):
                raise ValueError("secondary_terminal must be a canonical EndpointReference mapping.")
            secondary_reference = self._endpoint_reference(secondary_data)
            secondary_terminal = resolve_terminal_reference(context, secondary_reference)
        return MeasurementProvisioning.provision_channel(
            source=source,
            source_terminal=terminal,
            source_terminal_reference=reference,
            secondary_terminal=secondary_terminal,
            secondary_terminal_reference=secondary_reference,
            channel_id=channel_id,
            signal_type=signal_type,
            name=str(definition.get("name", "")),
            phase=phase,
            unit=str(definition.get("unit", "")),
            nominal_value=float(definition.get("nominal_value", 0.0)),
            scale=float(definition.get("scale", 1.0)),
            polarity=float(definition.get("polarity", 1.0)),
            timestamp_domain=definition.get("timestamp_domain"),
            stale_after=definition.get("stale_after"),
        )

    @staticmethod
    def _endpoint_reference(data: Mapping[str, Any]) -> EndpointReference:
        if data.get("kind") != "terminal":
            raise ValueError("Measurement channel source must use a terminal EndpointReference.")
        equipment_type = data.get("equipment_type")
        try:
            equipment_type = EquipmentType(equipment_type)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid measurement source equipment_type: {equipment_type!r}") from exc
        return EndpointReference.terminal(
            equipment_type=equipment_type,
            equipment_id=str(data["object_id"]),
            terminal_role=str(data["terminal_role"]),
        )

    @staticmethod
    def _enum_value(enum_type: type, value: Any, field: str) -> Any:
        try:
            return value if isinstance(value, enum_type) else enum_type(str(value).strip().upper())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid measurement {field}: {value!r}") from exc

    @staticmethod
    def _normalize_optional_id(value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            raise ValueError("Measurement producer_id must be a canonical non-empty string.")
        return value

    @staticmethod
    def _normalize_id(value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Measurement channel IDs and source IDs must be non-empty strings.")
        return value.strip()

    @staticmethod
    def _serialize_channel(channel: MeasurementChannel) -> dict[str, Any]:
        data = {
            "channel_id": channel.id,
            "signal_type": channel.signal_type.value,
            "name": channel.name,
            "source": channel.source_id,
            "secondary_terminal": (
                dict(channel.secondary_terminal.to_mapping())
                if channel.secondary_terminal is not None else None
            ),
            "phase": channel.phase.value,
            "unit": channel.unit,
            "nominal_value": channel.nominal_value,
            "scale": channel.scale,
            "polarity": channel.polarity,
            "timestamp_domain": channel.timestamp_domain,
            "stale_after": channel.stale_after,
            "producer_id": getattr(channel, "producer_id", None),
        }
        physical_reference = getattr(channel, "source_reference", None)
        if isinstance(physical_reference, MeasurementSourceReference):
            data["source_reference"] = physical_reference.to_mapping()
            data["source_installation_id"] = channel.source_installation_id
            return data
        terminal_reference = channel.source_terminal
        if not isinstance(terminal_reference, EndpointReference):
            raise ValueError(f"MeasurementChannel '{channel.id}' has no canonical source reference.")
        data["source_terminal"] = dict(terminal_reference.to_mapping())
        return data


def _validate_voltage_phase_binding(association: Any, phase: MeasurementPhase) -> None:
    """Require the configured voltage phase to match resolved primary conductors."""
    if association.primary_connection_arrangement == "PHASE_TO_NEUTRAL":
        phase_role = next(role for role in (association.primary_a_conductor_role, association.primary_b_conductor_role) if role != "N")
        expected = MeasurementPhase(phase_role)
    elif association.primary_connection_arrangement == "PHASE_TO_PHASE":
        pair = frozenset((association.primary_a_conductor_role, association.primary_b_conductor_role))
        phase_by_pair = {
            frozenset(("A", "B")): MeasurementPhase.AB,
            frozenset(("B", "C")): MeasurementPhase.BC,
            frozenset(("C", "A")): MeasurementPhase.CA,
        }
        try:
            expected = phase_by_pair[pair]
        except KeyError as exc:
            raise ValueError("PT/CVT phase-to-phase channel requires two distinct phase conductors.") from exc
    else:
        raise ValueError(f"Unsupported resolved PT/CVT primary arrangement: {association.primary_connection_arrangement!r}.")
    if phase is not expected:
        raise ValueError(f"PT/CVT channel phase {phase.value!r} does not match resolved primary conductors; expected {expected.value!r}.")


__all__ = ["MeasurementChannelService"]
