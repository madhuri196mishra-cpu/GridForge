# ============================================================
# File: core/application/services/measurement_channel_service.py
# GridForge V2 — Application Measurement Channel Lifecycle Service
# Author: Subhendu Mishra
# ============================================================

"""Application-owned, project-scoped logical measurement lifecycle."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
import json
from dataclasses import dataclass
import math
from threading import RLock
from typing import Any, Callable

from core.application.endpoint_resolver import resolve_terminal_reference
from core.application.results import ApplicationResult
from core.application.solver_provider import ElectricalExchangeFrame
from core.application.transaction import Transaction
from core.model import CurrentTransformer, EndpointReference, EquipmentType
from core.measurement.measurement_channel import (
    MeasurementChannel,
    MeasurementPhase,
    MeasurementQuality,
    MeasurementSignalType,
    MeasurementValidity,
)
from core.measurement.measurement_provisioning import MeasurementProvisioning
from core.network.network import Network
from core.network.voltage_instrument_measurement_association import VoltageInstrumentMeasurementAssociationResolver


@dataclass(frozen=True, slots=True)
class MeasurementFeedbackSnapshot:
    """Detached view of one authenticated channel sample for feedback consumers."""

    channel_id: str
    project_id: str
    activation_generation: int
    producer_id: str
    source_id: str
    value: float | complex | None
    timestamp: float | None
    timestamp_domain: str | None
    sample_sequence: int | None
    quality: str
    validity: str
    available: bool
    unit: str
    signal_type: str
    phase: str
    producer_clock_epoch: str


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
    producer_clock_epoch: str
    payload_digest: str | None = None
    acquisition_frame_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("producer_id", "project_id", "timestamp_domain", "signature", "channel_id", "producer_clock_epoch"):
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
        if self.acquisition_frame_id is not None and (
            not isinstance(self.acquisition_frame_id, str)
            or not self.acquisition_frame_id.strip()
            or self.acquisition_frame_id != self.acquisition_frame_id.strip()
        ):
            raise ValueError("acquisition_frame_id must be None or a canonical non-empty string.")
        if self.payload_digest is not None:
            if (not isinstance(self.payload_digest, str) or len(self.payload_digest) != 64
                    or any(character not in "0123456789abcdef" for character in self.payload_digest)):
                raise ValueError("payload_digest must be a lowercase SHA-256 hex digest.")


@dataclass(frozen=True, slots=True)
class ProducerClockEpochTransitionAuthorization:
    """Explicit signed authorization for one producer clock-incarnation change.\n\n    The configured verifier must authenticate signed_payload_digest and\n    authorize authorized_by for this project/channel operation.\n    """

    authorization_id: str
    authorized_by: str
    project_id: str
    activation_generation: int
    producer_id: str
    channel_id: str
    timestamp_domain: str
    previous_epoch: str
    new_epoch: str
    previous_sample_sequence: int
    first_sample_sequence: int
    minimum_timestamp: float
    signature: str

    @property
    def signed_payload(self) -> dict[str, Any]:
        """Canonical authorization fields; the detached signature is excluded."""
        return {
            "schema": "gridforge.producer-clock-epoch-transition.v1",
            "authorization_id": self.authorization_id,
            "authorized_by": self.authorized_by,
            "project_id": self.project_id,
            "activation_generation": self.activation_generation,
            "producer_id": self.producer_id,
            "channel_id": self.channel_id,
            "timestamp_domain": self.timestamp_domain,
            "previous_epoch": self.previous_epoch,
            "new_epoch": self.new_epoch,
            "previous_sample_sequence": self.previous_sample_sequence,
            "first_sample_sequence": self.first_sample_sequence,
            "minimum_timestamp": float(self.minimum_timestamp),
        }

    @property
    def signed_payload_digest(self) -> str:
        canonical = json.dumps(self.signed_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def __post_init__(self) -> None:
        for name in (
            "authorization_id", "authorized_by", "project_id", "producer_id",
            "channel_id", "timestamp_domain", "previous_epoch", "new_epoch", "signature",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        if self.previous_epoch == self.new_epoch:
            raise ValueError("A producer epoch transition must change the epoch.")
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        for name in ("previous_sample_sequence", "first_sample_sequence"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer.")
        if isinstance(self.minimum_timestamp, bool) or not isinstance(self.minimum_timestamp, (int, float)) or not math.isfinite(self.minimum_timestamp):
            raise ValueError("minimum_timestamp must be finite.")


@dataclass(frozen=True, slots=True)
class SolverMeasurementBinding:
    """Explicit identity/engineering contract between a solver result and a channel.

    This describes correspondence only. It does not grant authority to publish
    solver output as authenticated live telemetry.
    """

    binding_id: str
    producer_id: str
    channel_id: str
    equipment_id: str
    terminal_role: str
    signal_type: MeasurementSignalType
    phase: MeasurementPhase
    unit: str
    quantity: str
    secondary_terminal_role: str | None = None

    def __post_init__(self) -> None:
        for name in (
            "binding_id", "producer_id", "channel_id", "equipment_id",
            "terminal_role", "unit", "quantity",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        if self.secondary_terminal_role is not None and (
            not isinstance(self.secondary_terminal_role, str)
            or not self.secondary_terminal_role.strip()
            or self.secondary_terminal_role != self.secondary_terminal_role.strip()
        ):
            raise ValueError("secondary_terminal_role must be None or a canonical non-empty string.")
        if not isinstance(self.signal_type, MeasurementSignalType):
            raise TypeError("signal_type must be a MeasurementSignalType.")
        if not isinstance(self.phase, MeasurementPhase):
            raise TypeError("phase must be a MeasurementPhase.")



@dataclass(frozen=True, slots=True)
class SolverMeasurementResultAttestation:
    """Trusted provenance envelope for one solver-derived engineering result."""

    provider_id: str
    solver_instance_id: str
    project_id: str
    activation_generation: int
    frame_epoch: int
    frame_time: float
    topology_revision: int
    binding_id: str
    producer_id: str
    channel_id: str
    quantity: str
    unit: str
    phase: MeasurementPhase
    payload_digest: str
    signature: str

    def __post_init__(self) -> None:
        for name in (
            "provider_id", "solver_instance_id", "project_id", "binding_id",
            "producer_id", "channel_id", "quantity", "unit", "signature",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        for name in ("activation_generation", "frame_epoch", "topology_revision"):
            value = getattr(self, name)
            minimum = 1 if name == "activation_generation" else 0
            if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
                raise ValueError(f"{name} has an invalid integer value.")
        if isinstance(self.frame_time, bool) or not isinstance(self.frame_time, (int, float)) or not math.isfinite(self.frame_time):
            raise ValueError("frame_time must be finite.")
        if not isinstance(self.phase, MeasurementPhase):
            raise TypeError("phase must be a MeasurementPhase.")
        if (
            not isinstance(self.payload_digest, str)
            or len(self.payload_digest) != 64
            or any(character not in "0123456789abcdef" for character in self.payload_digest)
        ):
            raise ValueError("payload_digest must be a lowercase SHA-256 hex digest.")


@dataclass(frozen=True, slots=True)
class AuthorizedSolverMeasurementResult:
    """Application-authorized solver result; not a physical sensor sample."""

    binding_id: str
    channel_id: str
    value: float | complex
    frame_epoch: int
    frame_time: float
    topology_revision: int
    provider_id: str
    solver_instance_id: str


@dataclass(frozen=True, slots=True)
class MeasurementSamplePublication:
    """One authenticated channel update belonging to a committed acquisition frame."""

    channel_id: str
    value: float | complex
    attestation: MeasurementSampleAttestation
    quality: MeasurementQuality
    available: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.channel_id, str) or not self.channel_id.strip() or self.channel_id != self.channel_id.strip():
            raise ValueError("channel_id must be a canonical non-empty string.")
        if not isinstance(self.attestation, MeasurementSampleAttestation):
            raise TypeError("attestation must be MeasurementSampleAttestation.")
        if not isinstance(self.quality, MeasurementQuality):
            raise TypeError("quality must be MeasurementQuality.")
        if not isinstance(self.available, bool):
            raise TypeError("available must be bool.")
        if isinstance(self.value, bool) or not isinstance(self.value, (int, float, complex)):
            raise TypeError("measurement value must be numeric.")
        numeric = complex(self.value)
        if not (math.isfinite(numeric.real) and math.isfinite(numeric.imag)):
            raise ValueError("measurement value must be finite.")


@dataclass(frozen=True, slots=True)
class MeasurementFrameNotificationFailure:
    """A post-commit consumer notification failure; sample data remains committed."""

    channel_id: str
    message: str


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
        solver_result_verifier: Callable[[SolverMeasurementResultAttestation, SolverMeasurementBinding, float | complex], bool] | None = None,
        clock: Callable[[], float] | None = None,
        clock_domain: str | None = None,
        max_source_clock_skew_seconds: float = 2.0,
        execution_lock: Any | None = None,
        producer_epoch_transition_verifier: Callable[[ProducerClockEpochTransitionAuthorization, MeasurementChannel], bool] | None = None,
    ) -> None:
        if source_verifier is not None and not callable(source_verifier):
            raise TypeError("source_verifier must be callable when provided.")
        if solver_result_verifier is not None and not callable(solver_result_verifier):
            raise TypeError("solver_result_verifier must be callable when provided.")
        if producer_epoch_transition_verifier is not None and not callable(producer_epoch_transition_verifier):
            raise TypeError("producer_epoch_transition_verifier must be callable when provided.")
        if clock is not None and not callable(clock):
            raise TypeError("clock must be callable when provided.")
        if clock_domain is not None and (not isinstance(clock_domain, str) or not clock_domain.strip() or clock_domain != clock_domain.strip()):
            raise ValueError("clock_domain must be a canonical non-empty string.")
        if isinstance(max_source_clock_skew_seconds, bool) or not isinstance(max_source_clock_skew_seconds, (int, float)) or not math.isfinite(max_source_clock_skew_seconds) or max_source_clock_skew_seconds <= 0:
            raise ValueError("max_source_clock_skew_seconds must be finite and positive.")
        self._source_verifier = source_verifier
        self._producer_epoch_transition_verifier = producer_epoch_transition_verifier
        self._authorized_epoch_transitions: dict[str, ProducerClockEpochTransitionAuthorization] = {}
        self._solver_result_verifier = solver_result_verifier
        self._solver_instance_authorizer: Callable[[str, str, str, int], bool] | None = None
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
        self._instrumentation_wiring_provider: Callable[[], Any] | None = None

    def authorize_producer_clock_epoch_transition(
        self, authorization: ProducerClockEpochTransitionAuthorization,
    ) -> None:
        """Verify and stage one explicit, single-use producer-incarnation transition."""
        with self._execution_lock:
            if self._producer_epoch_transition_verifier is None:
                raise PermissionError("A trusted producer epoch-transition authorization verifier is not configured.")
            if not isinstance(authorization, ProducerClockEpochTransitionAuthorization):
                raise TypeError("authorization must be ProducerClockEpochTransitionAuthorization.")
            if self._context is None or self._project_id is None or self._activation_generation < 1:
                raise PermissionError("Producer epoch transition requires an active project.")
            channel = self.require(authorization.channel_id)
            current_epoch = getattr(channel, "producer_clock_epoch", None)
            if (
                authorization.project_id != self._project_id
                or authorization.activation_generation != self._activation_generation
                or authorization.producer_id != getattr(channel, "producer_id", None)
                or authorization.timestamp_domain != self._clock_domain
                or authorization.previous_epoch != current_epoch
                or authorization.previous_sample_sequence != channel.sample_sequence
                or not isinstance(channel.sample_sequence, int)
                or isinstance(channel.sample_sequence, bool)
                or channel.timestamp is None
                or authorization.minimum_timestamp <= channel.timestamp
                or not isinstance(current_epoch, str) or not current_epoch.strip()
            ):
                raise PermissionError("Producer epoch-transition authorization does not match the active project, channel or current producer incarnation.")
            if authorization.channel_id in self._authorized_epoch_transitions:
                raise PermissionError("A producer epoch transition is already staged for this channel.")
            try:
                verified = self._producer_epoch_transition_verifier(authorization, channel)
            except Exception as exc:
                raise PermissionError("Producer epoch-transition authorization verification failed.") from exc
            if verified is not True:
                raise PermissionError("Producer epoch-transition authorization was not authenticated.")
            self._authorized_epoch_transitions[authorization.channel_id] = authorization

    def bind_solver_instance_authorizer(
        self, authorizer: Callable[[str, str, str, int], bool] | None
    ) -> None:
        """Bind the Application orchestrator's active provider-instance authority."""
        if authorizer is not None and not callable(authorizer):
            raise TypeError("solver instance authorizer must be callable or None.")
        self._solver_instance_authorizer = authorizer

    def bind_instrumentation_wiring_provider(self, provider: Callable[[], Any] | None) -> None:
        """Bind the active project's canonical physical instrumentation inventory."""
        if provider is not None and not callable(provider):
            raise TypeError("instrumentation wiring provider must be callable or None.")
        self._instrumentation_wiring_provider = provider

    def unbind_instrumentation_wiring_provider(self, provider: Callable[[], Any]) -> bool:
        """Release only the matching physical-inventory provider owner."""
        if not callable(provider):
            raise TypeError("instrumentation wiring provider must be callable.")
        if self._instrumentation_wiring_provider != provider:
            return False
        self._instrumentation_wiring_provider = None
        return True

    def unbind_solver_instance_authorizer(
        self, authorizer: Callable[[str, str, str, int], bool]
    ) -> bool:
        """Release only the exact solver authority installed by this owner."""
        if not callable(authorizer):
            raise TypeError("solver instance authorizer must be callable.")
        if self._solver_instance_authorizer != authorizer:
            return False
        self._solver_instance_authorizer = None
        return True

    def unbind_channel_usage_validator(self, validator: Callable[[str], bool]) -> bool:
        """Release only the exact channel-usage validator installed by this owner."""
        if not callable(validator):
            raise TypeError("channel usage validator must be callable.")
        if self._channel_usage_validator != validator:
            return False
        self._channel_usage_validator = None
        return True

    def _require_voltage_secondary_circuit(
        self,
        channel: MeasurementChannel,
        *,
        inventory: Any | None = None,
        error_type: type[Exception] = ValueError,
    ) -> Any:
        """Require one in-service physical secondary circuit with exact terminal polarity."""
        if inventory is None:
            provider = getattr(self, "_instrumentation_wiring_provider", None)
            if provider is None:
                raise error_type(
                    "PT/CVT voltage channel has no canonical instrumentation-wiring inventory provider."
                )
            try:
                inventory = provider()
            except Exception as exc:
                raise error_type(
                    "PT/CVT physical secondary wiring inventory is unavailable."
                ) from exc
        circuits = tuple(
            item
            for item in getattr(inventory, "voltage_transformer_secondary_circuits", ())
            if getattr(item, "transformer_id", None) == channel.source_id
            and str(getattr(getattr(item, "transformer_kind", None), "value", "")).upper()
            == str(getattr(channel.source, "element_type", "")).upper()
            and str(getattr(item, "phase", "")).strip().upper()
            == str(getattr(channel.phase, "value", channel.phase)).strip().upper()
        )
        if len(circuits) != 1:
            raise error_type(
                f"PT/CVT voltage channel {channel.id!r} requires exactly one physical secondary circuit "
                f"for {channel.source_id!r}, phase {getattr(channel.phase, 'value', channel.phase)!s}; "
                f"found {len(circuits)}."
            )
        circuit = circuits[0]
        state = str(getattr(getattr(circuit, "state", None), "value", "")).strip().upper()
        if state != "IN_SERVICE":
            raise error_type(
                f"PT/CVT secondary circuit {circuit.id!r} is {state or 'UNSPECIFIED'}; "
                "available voltage samples require an IN_SERVICE physical circuit."
            )
        expected_roles = (
            ("secondary_a", "secondary_b")
            if str(getattr(channel.source, "element_type", "")).upper() == "PT"
            else ("X1", "X2")
        )
        circuit_source = (
            str(circuit.secondary_a_terminal.equipment_id),
            str(circuit.secondary_a_terminal.terminal_role),
        )
        circuit_return = (
            str(circuit.secondary_b_terminal.equipment_id),
            str(circuit.secondary_b_terminal.terminal_role),
        )
        channel_source = (
            str(channel.source_terminal.equipment_id),
            str(channel.source_terminal.terminal_role),
        )
        channel_return = (
            str(channel.secondary_terminal.equipment_id),
            str(channel.secondary_terminal.terminal_role),
        )
        expected_equipment_id = str(channel.source_id)
        if (
            circuit_source[0] != expected_equipment_id
            or circuit_return[0] != expected_equipment_id
            or channel_source[0] != expected_equipment_id
            or channel_return[0] != expected_equipment_id
            or (circuit_source[1], circuit_return[1]) != expected_roles
            or channel_source != circuit_source
            or channel_return != circuit_return
        ):
            raise error_type(
                f"PT/CVT channel {channel.id!r} terminal pair does not match the physical secondary circuit."
            )
        return circuit

    def validate_instrumentation_wiring_inventory(self, inventory: Any) -> None:
        """Reject inventory changes that orphan a configured PT/CVT voltage channel."""
        if not hasattr(inventory, "voltage_transformer_secondary_circuits"):
            raise TypeError("inventory must expose PT/CVT secondary circuits.")
        for channel in self._channels.values():
            if self._is_voltage_instrument_channel(channel):
                self._require_voltage_secondary_circuit(
                    channel, inventory=inventory, error_type=ValueError
                )

    def bind_sample_published_handler(
        self,
        handler: Callable[[str, float, float, str], Any] | None,
    ) -> None:
        """Bind the Application-owned protection trigger to trusted sample ingress."""
        if handler is not None and not callable(handler):
            raise TypeError("sample-published handler must be callable or None.")
        self._sample_published_handler = handler

    def unbind_sample_published_handler(
        self,
        handler: Callable[[str, float, float, str], Any],
    ) -> bool:
        """Release this owner's callback without removing a replacement binding."""
        if not callable(handler):
            raise TypeError("sample-published handler must be callable.")
        if self._sample_published_handler != handler:
            return False
        self._sample_published_handler = None
        return True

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

    def trusted_time(self) -> tuple[float, str]:
        """Capture a validated timestamp from the configured trusted source clock."""
        with self._execution_lock:
            if self._clock is None or not isinstance(self._clock_domain, str) or not self._clock_domain.strip():
                raise PermissionError("Trusted measurement clock authority is not configured.")
            try:
                value = self._clock()
            except Exception as exc:
                raise PermissionError("Trusted measurement clock is unavailable.") from exc
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise PermissionError("Trusted measurement clock returned an invalid timestamp.")
            return float(value), self._clock_domain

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

    def validate_solver_measurement_binding(
        self,
        binding: SolverMeasurementBinding,
    ) -> MeasurementChannel:
        """Validate an explicit solver-result binding against the active canonical channel."""
        if not isinstance(binding, SolverMeasurementBinding):
            raise TypeError("binding must be a SolverMeasurementBinding.")
        if self._context is None or self._network is None or self._project_id != self._context.project_id:
            raise RuntimeError("Solver measurement binding requires an active project and canonical Network.")
        channel = self.require(binding.channel_id)
        if channel.producer_id != binding.producer_id:
            raise ValueError("Solver binding producer identity does not match the configured channel producer.")
        source = channel.source
        source_id = getattr(source, "id", None)
        if source is None or source_id != binding.equipment_id:
            raise ValueError("Solver binding equipment identity does not match the channel source.")
        try:
            canonical_source = self._network.get_by_identity(binding.equipment_id)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Solver binding equipment is absent from the active canonical Network.") from exc
        if canonical_source is not source:
            raise ValueError("Solver binding source is not the active canonical equipment object.")
        terminal = channel.source_terminal
        if (
            terminal is None
            or terminal.equipment_id != binding.equipment_id
            or terminal.terminal_role != binding.terminal_role
        ):
            raise ValueError("Solver binding terminal identity/role does not match the channel source terminal.")
        secondary = channel.secondary_terminal
        actual_secondary_role = None if secondary is None else secondary.terminal_role
        if actual_secondary_role != binding.secondary_terminal_role:
            raise ValueError("Solver binding secondary terminal does not match the channel configuration.")
        if channel.signal_type is not binding.signal_type or channel.phase is not binding.phase:
            raise ValueError("Solver binding signal type or phase does not match the channel.")
        if channel.unit.strip().upper() != binding.unit.strip().upper():
            raise ValueError("Solver binding engineering unit does not match the channel.")
        if not binding.quantity.strip():
            raise ValueError("Solver binding quantity must identify an explicit solver result member.")
        return channel

    @staticmethod
    def solver_result_payload_digest(
        *,
        binding: SolverMeasurementBinding,
        value: float | complex,
        frame: ElectricalExchangeFrame,
        topology_revision: int,
        project_id: str,
        activation_generation: int,
        provider_id: str,
        solver_instance_id: str,
    ) -> str:
        """Return the canonical SHA-256 digest that a solver attestation must sign."""
        if not isinstance(binding, SolverMeasurementBinding):
            raise TypeError("binding must be a SolverMeasurementBinding.")
        if not isinstance(frame, ElectricalExchangeFrame):
            raise TypeError("frame must be an ElectricalExchangeFrame.")
        if isinstance(value, bool) or not isinstance(value, (int, float, complex)):
            raise TypeError("solver measurement value must be numeric.")
        numeric = complex(value)
        if not (math.isfinite(numeric.real) and math.isfinite(numeric.imag)):
            raise ValueError("solver measurement value must be finite.")
        if isinstance(topology_revision, bool) or not isinstance(topology_revision, int) or topology_revision < 0:
            raise ValueError("topology_revision must be a non-negative integer.")
        for name, identity in (
            ("project_id", project_id),
            ("provider_id", provider_id),
            ("solver_instance_id", solver_instance_id),
        ):
            if not isinstance(identity, str) or not identity.strip() or identity != identity.strip():
                raise ValueError(f"{name} must be a canonical non-empty string.")
        if isinstance(activation_generation, bool) or not isinstance(activation_generation, int) or activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if frame.topology_revision != topology_revision:
            raise ValueError("topology_revision must match the committed exchange frame.")
        canonical = {
            "schema": "gridforge.solver-measurement-result.v1",
            "project_id": project_id,
            "activation_generation": activation_generation,
            "provider_id": provider_id,
            "solver_instance_id": solver_instance_id,
            "frame_epoch": frame.epoch,
            "frame_time": float(frame.time),
            "topology_revision": topology_revision,
            "binding": {
                "binding_id": binding.binding_id,
                "producer_id": binding.producer_id,
                "channel_id": binding.channel_id,
                "equipment_id": binding.equipment_id,
                "terminal_role": binding.terminal_role,
                "secondary_terminal_role": binding.secondary_terminal_role,
                "signal_type": binding.signal_type.value,
                "phase": binding.phase.value,
                "unit": binding.unit,
                "quantity": binding.quantity,
            },
            "value": {"real": float(numeric.real), "imag": float(numeric.imag)},
        }
        payload = json.dumps(
            canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def authorize_solver_measurement_result(
        self,
        *,
        binding: SolverMeasurementBinding,
        value: float | complex,
        attestation: SolverMeasurementResultAttestation,
        frame: ElectricalExchangeFrame,
        topology_revision: int,
    ) -> AuthorizedSolverMeasurementResult:
        """Authenticate one solver result against the exact committed frame and project."""
        with self._execution_lock:
            if self._solver_result_verifier is None:
                raise PermissionError("Trusted solver-result provenance verification is not configured.")
            if not isinstance(attestation, SolverMeasurementResultAttestation):
                raise TypeError("attestation must be SolverMeasurementResultAttestation.")
            if not isinstance(frame, ElectricalExchangeFrame):
                raise TypeError("frame must be the committed ElectricalExchangeFrame.")
            channel = self.validate_solver_measurement_binding(binding)
            if isinstance(value, bool) or not isinstance(value, (int, float, complex)):
                raise TypeError("solver measurement value must be numeric.")
            numeric = complex(value)
            if not (math.isfinite(numeric.real) and math.isfinite(numeric.imag)):
                raise ValueError("solver measurement value must be finite.")
            if isinstance(topology_revision, bool) or not isinstance(topology_revision, int) or topology_revision < 0:
                raise ValueError("topology_revision must be a non-negative integer.")
            if frame.topology_revision != topology_revision:
                raise PermissionError("Committed exchange frame topology revision does not match the active topology.")
            expected = {
                "project_id": self._project_id,
                "activation_generation": self._activation_generation,
                "frame_epoch": frame.epoch,
                "frame_time": frame.time,
                "topology_revision": topology_revision,
                "binding_id": binding.binding_id,
                "producer_id": binding.producer_id,
                "channel_id": binding.channel_id,
                "quantity": binding.quantity,
                "unit": binding.unit,
                "phase": binding.phase,
            }
            for name, expected_value in expected.items():
                if getattr(attestation, name) != expected_value:
                    raise PermissionError(f"Solver-result attestation {name} does not match the active frame/binding.")
            authorizer = self._solver_instance_authorizer
            if authorizer is None:
                raise PermissionError("Application solver-instance authorization is not configured.")
            try:
                instance_authorized = authorizer(
                    attestation.provider_id, attestation.solver_instance_id,
                    attestation.project_id, attestation.activation_generation,
                )
            except Exception as exc:
                raise PermissionError("Application solver-instance authorization failed.") from exc
            if instance_authorized is not True:
                raise PermissionError("Attested solver instance is not active under the registered provider.")
            expected_digest = self.solver_result_payload_digest(
                binding=binding,
                value=value,
                frame=frame,
                topology_revision=topology_revision,
                project_id=self._project_id,
                activation_generation=self._activation_generation,
                provider_id=attestation.provider_id,
                solver_instance_id=attestation.solver_instance_id,
            )
            if attestation.payload_digest != expected_digest:
                raise PermissionError("Solver-result payload digest does not match the canonical frame/binding/value payload.")
            try:
                verified = self._solver_result_verifier(attestation, binding, value)
            except Exception as exc:
                raise PermissionError("Solver-result provenance verification failed.") from exc
            if verified is not True:
                raise PermissionError("Solver-result provenance was not authenticated.")
            return AuthorizedSolverMeasurementResult(
                binding_id=binding.binding_id,
                channel_id=channel.id,
                value=value,
                frame_epoch=attestation.frame_epoch,
                frame_time=float(attestation.frame_time),
                topology_revision=attestation.topology_revision,
                provider_id=attestation.provider_id,
                solver_instance_id=attestation.solver_instance_id,
            )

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
        complete attestation/value tuple, including producer_clock_epoch and
        payload_digest when supplied (for example, using a device certificate
        and signature). The acquisition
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
            current_epoch = getattr(channel, "producer_clock_epoch", None)
            staged_transition = self._authorized_epoch_transitions.get(channel.id)
            epoch_transition = current_epoch is not None and current_epoch != attestation.producer_clock_epoch
            if staged_transition is not None and not epoch_transition:
                # An old-incarnation sample after staging invalidates the
                # one-shot authorization; it cannot be carried forward after
                # the baseline sequence has advanced.
                self._authorized_epoch_transitions.pop(channel.id, None)
                staged_transition = None
            if epoch_transition:
                if (
                    staged_transition is None
                    or staged_transition.previous_epoch != current_epoch
                    or staged_transition.new_epoch != attestation.producer_clock_epoch
                    or staged_transition.project_id != self._project_id
                    or staged_transition.activation_generation != self._activation_generation
                    or staged_transition.producer_id != attestation.producer_id
                    or staged_transition.timestamp_domain != attestation.timestamp_domain
                    or staged_transition.previous_sample_sequence != channel.sample_sequence
                    or attestation.sample_sequence != staged_transition.first_sample_sequence
                    or attestation.timestamp < staged_transition.minimum_timestamp
                    or (channel.timestamp is not None and attestation.timestamp <= channel.timestamp)
                ):
                    raise PermissionError("Measurement producer clock epoch changed without a matching, authenticated recommissioning authorization and first-sample baseline.")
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
            if not epoch_transition and channel.sample_sequence is not None and attestation.sample_sequence <= channel.sample_sequence:
                raise ValueError("Measurement sample sequence must increase monotonically within a producer clock epoch.")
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
                acquisition_frame_id=attestation.acquisition_frame_id,
                producer_clock_epoch=attestation.producer_clock_epoch,
            )
            if epoch_transition:
                self._authorized_epoch_transitions.pop(channel.id, None)
            handler = self._sample_published_handler
            if handler is not None:
                return handler(
                    channel.id,
                    float(attestation.timestamp),
                    float(trusted_now),
                    attestation.acquisition_frame_id or "",
                )
            return None

    def publish_samples(
        self,
        publications: Sequence[MeasurementSamplePublication],
        *,
        acquisition_frame_id: str,
    ) -> tuple[Any, ...]:
        """Atomically commit one authenticated multi-channel acquisition frame.

        All sample mutations are validated and applied under the shared
        Application execution lock before any Protection callback is invoked.
        If validation or mutation fails, every affected channel sample is
        restored. The existing per-channel callback contract is preserved and
        each callback observes the fully committed frame.
        """
        if not isinstance(publications, Sequence) or isinstance(publications, (str, bytes)):
            raise TypeError("publications must be a sequence of MeasurementSamplePublication values.")
        if not publications:
            raise ValueError("A measurement publication frame cannot be empty.")
        if not isinstance(acquisition_frame_id, str) or not acquisition_frame_id.strip() or acquisition_frame_id != acquisition_frame_id.strip():
            raise ValueError("acquisition_frame_id must be a canonical non-empty string.")
        if any(not isinstance(item, MeasurementSamplePublication) for item in publications):
            raise TypeError("Every publication must be a MeasurementSamplePublication.")
        channel_ids = [item.channel_id for item in publications]
        if len(set(channel_ids)) != len(channel_ids):
            raise ValueError("A measurement publication frame cannot update one channel more than once.")

        first = publications[0].attestation
        frame_identity = (
            first.project_id, first.activation_generation, first.timestamp,
            first.timestamp_domain, first.acquisition_frame_id,
        )
        if first.acquisition_frame_id != acquisition_frame_id:
            raise ValueError("Measurement attestation frame identity does not match acquisition_frame_id.")
        for item in publications:
            attestation = item.attestation
            if (
                attestation.project_id, attestation.activation_generation,
                attestation.timestamp, attestation.timestamp_domain,
                attestation.acquisition_frame_id,
            ) != frame_identity:
                raise ValueError("All samples in a frame must share project, activation, timestamp, clock domain and frame ID; producer epochs are channel-specific.")
            if attestation.channel_id != item.channel_id:
                raise PermissionError("Publication channel identity does not match its signed attestation.")
            if attestation.quality is not item.quality or attestation.available is not item.available:
                raise PermissionError("Publication quality/availability does not match its signed attestation.")

        with self._execution_lock:
            if self._clock is None:
                raise PermissionError("Trusted measurement clock is not configured.")
            try:
                trusted_now = self._clock()
            except Exception as exc:
                raise PermissionError("Trusted measurement clock is unavailable.") from exc
            if isinstance(trusted_now, bool) or not isinstance(trusted_now, (int, float)) or not math.isfinite(trusted_now):
                raise PermissionError("Trusted measurement clock returned an invalid timestamp.")
            resolved: list[tuple[MeasurementSamplePublication, MeasurementChannel]] = []
            states: dict[str, tuple[Any, ...]] = {}
            for item in publications:
                channel = self.require(item.channel_id)
                resolved.append((item, channel))
                states[channel.id] = (
                    channel.raw_value, channel.timestamp, channel.timestamp_domain,
                    channel.quality, channel.available, channel.sample_sequence,
                    channel.acquisition_frame_id, channel.producer_clock_epoch,
                    self._authorized_epoch_transitions.get(channel.id),
                )
            handler = self._sample_published_handler
            try:
                self._sample_published_handler = None
                for item, channel in resolved:
                    self.publish_sample(
                        channel.id, item.value, attestation=item.attestation,
                        quality=item.quality, available=item.available,
                    )
            except BaseException:
                for channel_id, state in states.items():
                    channel = self._channels.get(channel_id)
                    if channel is not None:
                        (
                            channel.raw_value, channel.timestamp, channel.timestamp_domain,
                            channel.quality, channel.available, channel.sample_sequence,
                            channel.acquisition_frame_id, channel.producer_clock_epoch,
                            authorized_transition,
                        ) = state
                        if authorized_transition is not None:
                            self._authorized_epoch_transitions[channel_id] = authorized_transition
                raise
            finally:
                self._sample_published_handler = handler

            if handler is None:
                return ()
            notifications: list[Any] = []
            for _, channel in resolved:
                try:
                    notifications.append(
                        handler(channel.id, float(first.timestamp), float(trusted_now), acquisition_frame_id)
                    )
                except Exception as exc:
                    # Sample commit is already complete. Continue notifying the
                    # remaining channels and return an explicit per-channel
                    # failure instead of misreporting the frame as rolled back.
                    notifications.append(MeasurementFrameNotificationFailure(
                        channel_id=channel.id,
                        message=str(exc) or exc.__class__.__name__,
                    ))
            return tuple(notifications)

    def read_feedback_snapshot(self, channel_id: str) -> MeasurementFeedbackSnapshot:
        """Capture authenticated sample provenance and trusted freshness for Control feedback.

        The method exposes no mutable MeasurementChannel object. Unavailable,
        stale or invalid samples carry no value so consumers cannot mistake a
        retained last-good value for current equipment state.
        """
        with self._execution_lock:
            if self._context is None or self._project_id is None or self._activation_generation < 1:
                raise PermissionError("Control feedback requires an active project measurement registry.")
            if self._clock is None or self._clock_domain is None or self._source_verifier is None:
                raise PermissionError("Trusted measurement source verification and clock authority are not configured.")
            channel = self.require(channel_id)
            if not isinstance(channel.producer_id, str) or not channel.producer_id.strip():
                raise PermissionError("Control feedback channel has no configured producer identity.")
            if channel.timestamp is None or channel.timestamp_domain is None or channel.sample_sequence is None or not isinstance(channel.producer_clock_epoch, str) or not channel.producer_clock_epoch.strip():
                raise PermissionError("Control feedback channel has no authenticated sample provenance, including producer clock epoch.")
            if channel.stale_after is None:
                raise PermissionError("Control feedback channel has no configured freshness ceiling.")
            if channel.timestamp_domain != self._clock_domain:
                raise PermissionError("Control feedback channel timestamp domain is not trusted by the Application.")
            try:
                trusted_now = self._clock()
            except Exception as exc:
                raise PermissionError("Trusted measurement clock is unavailable.") from exc
            if isinstance(trusted_now, bool) or not isinstance(trusted_now, (int, float)) or not math.isfinite(trusted_now):
                raise PermissionError("Trusted measurement clock returned an invalid timestamp.")
            if channel.timestamp > trusted_now:
                raise PermissionError("Control feedback sample is future-dated against the trusted clock.")
            validity = channel.validity(current_time=float(trusted_now))
            is_valid = validity is MeasurementValidity.VALID
            value = channel.value if is_valid else None
            source_id = str(getattr(channel, "source_id", "")).strip()
            if not source_id:
                raise PermissionError("Control feedback channel has no canonical engineering source identity.")
            return MeasurementFeedbackSnapshot(
                channel_id=channel.id,
                project_id=self._project_id,
                activation_generation=self._activation_generation,
                producer_id=channel.producer_id,
                source_id=source_id,
                value=value,
                timestamp=float(channel.timestamp),
                timestamp_domain=channel.timestamp_domain,
                sample_sequence=channel.sample_sequence,
                quality=str(getattr(channel.quality, "value", channel.quality)),
                validity=str(getattr(validity, "value", validity)),
                available=bool(channel.available),
                unit=str(channel.unit),
                signal_type=str(getattr(channel.signal_type, "value", channel.signal_type)),
                phase=str(getattr(channel.phase, "value", channel.phase)),
                producer_clock_epoch=channel.producer_clock_epoch,
            )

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
    ) -> Any:
        """Reconstruct candidate project channels and return one rollback callback."""
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 0:
            raise ValueError("Measurement activation generation must be a non-negative integer.")
        if context is not None and generation < 1:
            raise ValueError("An active project measurement registry requires a positive activation generation.")
        if context is None:
            if definitions:
                raise ValueError("A project-less measurement activation cannot contain channel definitions.")
            next_channels: dict[str, MeasurementChannel] = {}
            next_project_id = None
        else:
            if not isinstance(network, Network):
                raise TypeError("network must be a Network.")
            next_channels = {}
            next_project_id = context.project_id
            for definition in definitions:
                channel = self._provision_definition(context, network, definition)
                if channel.id in next_channels:
                    raise ValueError(f"Duplicate measurement channel ID: {channel.id}")
                if isinstance(channel.source, CurrentTransformer):
                    self._validate_ct_channel_definition(definition, channel, existing_channels=next_channels)
                    channel.reset(
                        0.0, quality=MeasurementQuality.UNKNOWN, available=False,
                        timestamp=None, sample_sequence=None,
                    )
                elif channel.signal_type is MeasurementSignalType.TEMPERATURE:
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
        self._authorized_epoch_transitions.clear()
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
        self._require_voltage_secondary_circuit(channel, error_type=ValueError)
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
        # Channel definition validation is not enough: the physical secondary
        # inventory may have changed since authoring or project activation.
        self._require_voltage_secondary_circuit(channel, error_type=PermissionError)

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

    def _provision_definition(self, context: Any, network: Network, definition: Mapping[str, Any]) -> MeasurementChannel:
        if not isinstance(definition, Mapping):
            raise TypeError("Measurement channel definition must be a mapping.")
        channel_id = self._normalize_id(definition.get("channel_id", definition.get("id")))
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
        source_reference = channel.source_terminal
        if not isinstance(source_reference, EndpointReference):
            raise ValueError(f"MeasurementChannel '{channel.id}' has no canonical source EndpointReference.")
        return {
            "channel_id": channel.id,
            "signal_type": channel.signal_type.value,
            "name": channel.name,
            "source": channel.source_id,
            "source_terminal": dict(source_reference.to_mapping()),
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


__all__ = ["MeasurementSampleAttestation", "MeasurementFeedbackSnapshot", "MeasurementChannelService"]
