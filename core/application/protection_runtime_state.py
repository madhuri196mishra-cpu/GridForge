"""Typed, project-scoped persistence contract for ANSI 24/32 timing state.

Only the explicit pickup timer, accepted sample identity and operated latch are
persisted. Generic RelayBase runtime mappings are never serialized.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from typing import Any, Mapping

SCHEMA_VERSION = 2


class ProtectionRuntimeRestorePending(RuntimeError):
    """Authenticated acquisition has not yet supplied a complete restorable sample set."""

_SEQUENCE_COUNTS = {"24": 2, "32": 1}


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{name} must be a canonical non-empty string.")
    return value


def _time(value: Any, name: str, *, optional: bool = False) -> float | None:
    if optional and value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{name} must be finite non-negative numeric data.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be finite non-negative numeric data.") from exc
    if not math.isfinite(number) or number < 0.0:
        raise ValueError(f"{name} must be finite non-negative numeric data.")
    return number


@dataclass(frozen=True, slots=True)
class ProtectionRuntimeDispositionAuthorization:
    """Signed operator decision to discard one exact incompatible timer snapshot set."""

    authorization_id: str
    authorized_by: str
    reason: str
    project_id: str
    activation_generation: int
    configuration_revision: str
    snapshot_set_digest: str
    signature: str

    def __post_init__(self) -> None:
        for name in (
            "authorization_id", "authorized_by", "reason", "project_id",
            "configuration_revision", "snapshot_set_digest", "signature",
        ):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        if len(self.snapshot_set_digest) != 64 or any(ch not in "0123456789abcdef" for ch in self.snapshot_set_digest):
            raise ValueError("snapshot_set_digest must be a lowercase SHA-256 digest.")

    @property
    def signed_payload(self) -> dict[str, Any]:
        return {
            "schema": "gridforge.protection-runtime-disposition.v1",
            "action": "discard_incompatible_timer_state_and_reinitialize",
            "authorization_id": self.authorization_id,
            "authorized_by": self.authorized_by,
            "reason": self.reason,
            "project_id": self.project_id,
            "activation_generation": self.activation_generation,
            "configuration_revision": self.configuration_revision,
            "snapshot_set_digest": self.snapshot_set_digest,
        }

    @property
    def signed_payload_digest(self) -> str:
        canonical = json.dumps(self.signed_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def protection_runtime_snapshot_set_digest(payloads: tuple[Mapping[str, Any], ...]) -> str:
    """Digest the exact ordered pending snapshot set before operator disposition."""
    canonical = json.dumps(list(payloads), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ProtectionRuntimeIdentity:
    project_id: str
    activation_generation: int
    configuration_revision: str
    relay_id: str
    element_id: str
    function_code: str
    generator_id: str

    def __post_init__(self) -> None:
        for name in ("project_id", "configuration_revision", "relay_id", "element_id", "generator_id"):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be a positive integer.")
        code = _text(self.function_code, "function_code").upper()
        if code not in _SEQUENCE_COUNTS:
            raise ValueError("Only ANSI 24 and ANSI 32 runtime state is supported.")
        object.__setattr__(self, "function_code", code)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "activation_generation": self.activation_generation,
            "configuration_revision": self.configuration_revision,
            "relay_id": self.relay_id,
            "element_id": self.element_id,
            "function_code": self.function_code,
            "generator_id": self.generator_id,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProtectionRuntimeIdentity":
        if not isinstance(payload, Mapping):
            raise TypeError("Protection runtime identity must be an object.")
        return cls(**{name: payload[name] for name in (
            "project_id", "activation_generation", "configuration_revision",
            "relay_id", "element_id", "function_code", "generator_id",
        )})


@dataclass(frozen=True, slots=True)
class ProtectionRuntimeStateSnapshot:
    identity: ProtectionRuntimeIdentity
    timestamp_domain: str
    last_timestamp: float
    sample_sequences: tuple[int, ...]
    producer_clock_epochs: tuple[str, ...]
    pickup_started_at: float | None
    operated_latched: bool
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("Unsupported Protection runtime snapshot schema.")
        if not isinstance(self.identity, ProtectionRuntimeIdentity):
            raise TypeError("identity must be ProtectionRuntimeIdentity.")
        object.__setattr__(self, "timestamp_domain", _text(self.timestamp_domain, "timestamp_domain"))
        object.__setattr__(self, "last_timestamp", _time(self.last_timestamp, "last_timestamp"))
        expected = _SEQUENCE_COUNTS[self.identity.function_code]
        sequences = tuple(self.sample_sequences)
        if len(sequences) != expected or any(isinstance(item, bool) or not isinstance(item, int) or item < 0 for item in sequences):
            raise ValueError("Sample sequence shape is invalid for the Protection function.")
        object.__setattr__(self, "sample_sequences", sequences)
        epochs = tuple(self.producer_clock_epochs)
        if len(epochs) != expected:
            raise ValueError("Producer clock epoch count is invalid for the Protection function.")
        object.__setattr__(self, "producer_clock_epochs", tuple(_text(item, "producer_clock_epoch") for item in epochs))
        started = _time(self.pickup_started_at, "pickup_started_at", optional=True)
        if started is not None and started > self.last_timestamp:
            raise ValueError("Pickup start cannot be later than the last accepted sample.")
        object.__setattr__(self, "pickup_started_at", started)
        if not isinstance(self.operated_latched, bool):
            raise ValueError("operated_latched must be boolean.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "identity": self.identity.to_dict(),
            "timestamp_domain": self.timestamp_domain,
            "last_timestamp": self.last_timestamp,
            "sample_sequences": list(self.sample_sequences),
            "producer_clock_epochs": list(self.producer_clock_epochs),
            "pickup_started_at": self.pickup_started_at,
            "operated_latched": self.operated_latched,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProtectionRuntimeStateSnapshot":
        if not isinstance(payload, Mapping):
            raise TypeError("Protection runtime snapshot must be an object.")
        return cls(
            schema_version=payload.get("schema_version"),
            identity=ProtectionRuntimeIdentity.from_dict(payload.get("identity")),
            timestamp_domain=payload.get("timestamp_domain"),
            last_timestamp=payload.get("last_timestamp"),
            sample_sequences=tuple(payload.get("sample_sequences", ())),
            producer_clock_epochs=tuple(payload.get("producer_clock_epochs", ())),
            pickup_started_at=payload.get("pickup_started_at"),
            operated_latched=payload.get("operated_latched"),
        )


def capture_protection_runtime_state(
    relay: Any, *, identity: ProtectionRuntimeIdentity,
) -> ProtectionRuntimeStateSnapshot | None:
    """Capture explicit ANSI 24/32 timer state from one physical relay."""
    if getattr(relay, "relay_id", None) != identity.relay_id:
        raise ValueError("Physical relay identity does not match the runtime identity.")
    prefix = f"ansi{identity.function_code}"
    keys = (f"{prefix}_sample", f"{prefix}_pickup_started", f"{prefix}_latched")
    present = tuple(bool(relay.runtime_has(key)) for key in keys)
    if not any(present):
        return None
    sample = relay.runtime_get(keys[0])
    if not isinstance(sample, tuple) or len(sample) != 4:
        raise ValueError("Protection timing state is incomplete or lacks authenticated producer epochs.")
    timestamp, sequences, domain, epochs = sample
    return ProtectionRuntimeStateSnapshot(
        identity=identity,
        timestamp_domain=domain,
        last_timestamp=timestamp,
        sample_sequences=tuple(sequences),
        producer_clock_epochs=tuple(epochs),
        pickup_started_at=relay.runtime_get(keys[1]),
        operated_latched=relay.runtime_get(keys[2], False),
    )


def validate_protection_runtime_state_restore(
    relay: Any, snapshot: ProtectionRuntimeStateSnapshot, *,
    expected_identity: ProtectionRuntimeIdentity,
    expected_timestamp_domain: str,
    expected_producer_clock_epochs: tuple[str, ...],
) -> tuple[str, str, str, tuple[Any, ...]]:
    """Validate a restore completely and return a mutation plan without changing state."""
    if not isinstance(snapshot, ProtectionRuntimeStateSnapshot):
        raise TypeError("snapshot must be ProtectionRuntimeStateSnapshot.")
    source = snapshot.identity
    comparable = ProtectionRuntimeIdentity(
        project_id=source.project_id,
        activation_generation=expected_identity.activation_generation,
        configuration_revision=source.configuration_revision,
        relay_id=source.relay_id,
        element_id=source.element_id,
        function_code=source.function_code,
        generator_id=source.generator_id,
    )
    if comparable != expected_identity:
        raise ValueError("Protection runtime snapshot identity is stale or incompatible.")
    if snapshot.timestamp_domain != _text(expected_timestamp_domain, "expected_timestamp_domain"):
        raise ValueError("Protection runtime timestamp domain is incompatible.")
    epochs = tuple(_text(item, "expected_producer_clock_epoch") for item in expected_producer_clock_epochs)
    if snapshot.producer_clock_epochs != epochs:
        raise ValueError("Protection runtime producer clock epoch is incompatible with the active acquisition incarnation.")
    if getattr(relay, "relay_id", None) != expected_identity.relay_id:
        raise ValueError("Target physical relay identity does not match.")
    prefix = f"ansi{expected_identity.function_code}"
    sample_key, pickup_key, latch_key = f"{prefix}_sample", f"{prefix}_pickup_started", f"{prefix}_latched"
    sample = (
        snapshot.last_timestamp, snapshot.sample_sequences,
        snapshot.timestamp_domain, snapshot.producer_clock_epochs,
    )
    return sample_key, pickup_key, latch_key, sample


def restore_protection_runtime_state(
    relay: Any, snapshot: ProtectionRuntimeStateSnapshot, *,
    expected_identity: ProtectionRuntimeIdentity,
    expected_timestamp_domain: str,
    expected_producer_clock_epochs: tuple[str, ...],
) -> None:
    """Restore only after exact project/configuration/relay/producer validation."""
    sample_key, pickup_key, latch_key, sample = validate_protection_runtime_state_restore(
        relay, snapshot,
        expected_identity=expected_identity,
        expected_timestamp_domain=expected_timestamp_domain,
        expected_producer_clock_epochs=expected_producer_clock_epochs,
    )
    # All identity and payload checks complete before the first mutation.
    for key in (sample_key, pickup_key, latch_key):
        if relay.runtime_has(key):
            relay.runtime_remove(key)
    relay.runtime_set(sample_key, sample)
    if snapshot.pickup_started_at is not None:
        relay.runtime_set(pickup_key, snapshot.pickup_started_at)
    if snapshot.operated_latched:
        relay.runtime_set(latch_key, True)



__all__ = [
    "SCHEMA_VERSION", "ProtectionRuntimeIdentity", "ProtectionRuntimeStateSnapshot",
    "ProtectionRuntimeDispositionAuthorization", "protection_runtime_snapshot_set_digest",
    "capture_protection_runtime_state", "validate_protection_runtime_state_restore",
    "restore_protection_runtime_state",
]
