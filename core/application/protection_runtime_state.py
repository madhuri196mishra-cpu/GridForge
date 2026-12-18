"""Application-owned, typed persistence boundary for ANSI 24/32 runtime state.

RelayBase deliberately owns transient execution state and has no persistence
API. This module is the explicit adapter boundary: it captures only the
documented timing/sample/latch fields for ANSI 24 and ANSI 32. It never
serializes the RelayBase runtime mapping wholesale.

The caller must supply authoritative project/session/configuration identities.
Restoration validates all identities and payload invariants before mutating the
target relay. The owning Application transaction remains responsible for
coordinating persistence with project lifecycle and rollback.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math
from typing import Any


SCHEMA_VERSION = 2
_SUPPORTED_FUNCTIONS = {"24": 2, "32": 1}


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be finite numeric data.")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be finite numeric data.") from exc
    if not math.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and non-negative.")
    return result


@dataclass(frozen=True, slots=True)
class ProtectionRuntimeIdentity:
    project_id: str
    activation_generation: str
    configuration_revision: str
    relay_id: str
    element_id: str
    function_code: str
    generator_id: str

    def __post_init__(self) -> None:
        for name in (
            "project_id", "activation_generation", "configuration_revision",
            "relay_id", "element_id", "generator_id",
        ):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        code = _text(self.function_code, "function_code")
        if code not in _SUPPORTED_FUNCTIONS:
            raise ValueError("Only ANSI 24 and ANSI 32 runtime state is supported.")
        object.__setattr__(self, "function_code", code)


@dataclass(frozen=True, slots=True)
class ProtectionRuntimeStateSnapshot:
    schema_version: int
    identity: ProtectionRuntimeIdentity
    timestamp_domain: str
    last_timestamp: float
    sample_sequences: tuple[int, ...]
    producer_clock_epochs: tuple[str, ...]
    pickup_started_at: float | None
    operated_latched: bool

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("Unsupported protection runtime snapshot schema.")
        domain = _text(self.timestamp_domain, "timestamp_domain")
        object.__setattr__(self, "timestamp_domain", domain)
        last = _finite(self.last_timestamp, "last_timestamp")
        object.__setattr__(self, "last_timestamp", last)
        sequences = tuple(self.sample_sequences)
        expected = _SUPPORTED_FUNCTIONS[self.identity.function_code]
        if len(sequences) != expected or any(
            isinstance(item, bool) or not isinstance(item, int) or item < 0
            for item in sequences
        ):
            raise ValueError("Sample sequence shape is invalid for the protection function.")
        object.__setattr__(self, "sample_sequences", sequences)
        epochs = tuple(self.producer_clock_epochs)
        if len(epochs) != expected or any(
            not isinstance(epoch, str) or not epoch or epoch != epoch.strip()
            for epoch in epochs
        ):
            raise ValueError("Producer clock epoch shape or canonical identity is invalid for the protection function.")
        object.__setattr__(self, "producer_clock_epochs", epochs)
        if self.pickup_started_at is not None:
            started = _finite(self.pickup_started_at, "pickup_started_at")
            if started > last:
                raise ValueError("Pickup start cannot be later than the last accepted sample.")
            object.__setattr__(self, "pickup_started_at", started)
        if not isinstance(self.operated_latched, bool):
            raise ValueError("operated_latched must be boolean.")


def _runtime_keys(function_code: str) -> tuple[str, str, str]:
    prefix = f"ansi{function_code}"
    return (
        f"{prefix}_sample",
        f"{prefix}_pickup_started",
        f"{prefix}_latched",
    )


def capture_protection_runtime_state(
    relay: Any, *, identity: ProtectionRuntimeIdentity,
) -> ProtectionRuntimeStateSnapshot:
    """Capture the explicit ANSI 24/32 timing state from one RelayBase."""
    if getattr(relay, "element_id", None) != identity.element_id:
        raise ValueError("Protection element identity does not match the relay.")
    if str(getattr(relay, "function_code", "")) != identity.function_code:
        raise ValueError("Protection function code does not match the relay.")
    sample_key, pickup_key, latch_key = _runtime_keys(identity.function_code)
    sample = relay.runtime_get(sample_key)
    if not isinstance(sample, tuple) or len(sample) != 4:
        raise ValueError("No valid accepted sample state with authenticated clock epochs is available to snapshot.")
    timestamp, sequences, domain, epochs = sample
    return ProtectionRuntimeStateSnapshot(
        schema_version=SCHEMA_VERSION,
        identity=identity,
        timestamp_domain=domain,
        last_timestamp=timestamp,
        sample_sequences=tuple(sequences),
        producer_clock_epochs=tuple(epochs),
        pickup_started_at=relay.runtime_get(pickup_key),
        operated_latched=relay.runtime_get(latch_key, False),
    )


def restore_protection_runtime_state(
    relay: Any,
    snapshot: ProtectionRuntimeStateSnapshot,
    *,
    expected_identity: ProtectionRuntimeIdentity,
    expected_timestamp_domain: str,
    expected_producer_clock_epochs: tuple[str, ...],
) -> None:
    """Restore into the current activation after validating saved provenance.

    The snapshot's activation_generation identifies the session that produced
    it. expected_identity must describe the currently active session; only
    this generation field may differ. Project, configuration revision,
    physical relay, element, function and generator identities must still
    match exactly.
    """
    if not isinstance(snapshot, ProtectionRuntimeStateSnapshot):
        raise TypeError("snapshot must be ProtectionRuntimeStateSnapshot.")
    # A persisted snapshot records the source activation generation. Opening
    # the same project creates a new generation, so generation provenance must
    # be retained but must not be mistaken for project/configuration identity.
    # Every other identity dimension remains exact; the caller supplies the
    # currently active generation in expected_identity.
    comparable_source = replace(
        snapshot.identity,
        activation_generation=expected_identity.activation_generation,
    )
    if comparable_source != expected_identity:
        raise ValueError("Protection runtime snapshot identity is stale or incompatible.")
    if snapshot.timestamp_domain != _text(expected_timestamp_domain, "expected_timestamp_domain"):
        raise ValueError("Protection runtime timestamp domain is incompatible.")
    expected_epochs = tuple(expected_producer_clock_epochs)
    if len(expected_epochs) != len(snapshot.sample_sequences) or any(
        not isinstance(epoch, str) or not epoch or epoch != epoch.strip()
        for epoch in expected_epochs
    ):
        raise ValueError("Expected authenticated producer clock epoch identity is invalid.")
    if snapshot.producer_clock_epochs != expected_epochs:
        raise ValueError("Protection runtime producer clock epoch is incompatible with the active acquisition incarnation.")
    if getattr(relay, "element_id", None) != expected_identity.element_id:
        raise ValueError("Target protection element identity does not match.")
    if str(getattr(relay, "function_code", "")) != expected_identity.function_code:
        raise ValueError("Target protection function code does not match.")

    sample_key, pickup_key, latch_key = _runtime_keys(expected_identity.function_code)
    sample = (
        snapshot.last_timestamp, snapshot.sample_sequences,
        snapshot.timestamp_domain, snapshot.producer_clock_epochs,
    )
    # All validation is complete before the first mutation.
    for key in (sample_key, pickup_key, latch_key):
        if relay.runtime_has(key):
            relay.runtime_remove(key)
    relay.runtime_set(sample_key, sample)
    if snapshot.pickup_started_at is not None:
        relay.runtime_set(pickup_key, snapshot.pickup_started_at)
    if snapshot.operated_latched:
        relay.runtime_set(latch_key, True)


__all__ = [
    "SCHEMA_VERSION",
    "ProtectionRuntimeIdentity",
    "ProtectionRuntimeStateSnapshot",
    "capture_protection_runtime_state",
    "restore_protection_runtime_state",
]
