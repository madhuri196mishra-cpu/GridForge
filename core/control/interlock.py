"""Project-owned immutable Control interlock contract.

Author: Subhendu Mishra
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Any, Mapping


class SignalQuality(str, Enum):
    VALID = "valid"
    INVALID = "invalid"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    WRONG_TYPE = "wrong_type"
    MISSING = "missing"


SUPPORTED_INTERLOCK_CONDITIONS = frozenset({"all_required_inputs_true"})
SUPPORTED_INTERLOCK_QUALITY_POLICIES = frozenset({"require_valid_fresh"})


@dataclass(frozen=True, slots=True)
class InterlockResult:
    allowed: bool
    diagnostic: str
    quality: SignalQuality = SignalQuality.VALID
    input_names: tuple[str, ...] = ()
    source_identities: tuple[tuple[str, str, str, str], ...] = ()

    def __post_init__(self) -> None:
        names = tuple(str(name).strip() for name in self.input_names)
        if any(not name for name in names) or len(set(names)) != len(names):
            raise ValueError("input_names must contain unique non-empty names.")
        object.__setattr__(self, "input_names", names)
        identities = tuple(tuple(str(part).strip() for part in item) for item in self.source_identities)
        if any(len(item) != 4 or any(not part for part in item) for item in identities):
            raise ValueError("source_identities must contain four-part non-empty source identities.")
        object.__setattr__(self, "source_identities", identities)


@dataclass(frozen=True, slots=True)
class ControlInterlock:
    """Immutable configuration gate; runtime input values remain external.

    Only explicitly implemented condition and quality policies are accepted.
    The quality policy requires an explicit `valid` quality marker for each
    required input. Every input must carry a finite timestamp. Non-measurement
    envelopes must match the cycle time exactly; measurement envelopes require
    the exact trusted clock domain and an explicit bounded `stale_after`
    policy. Missing quality, timestamp, domain or freshness policy fails closed.
    """

    interlock_id: str
    required_inputs: tuple[str, ...] = ()
    condition: str = "all_required_inputs_true"
    quality_policy: str = "require_valid_fresh"

    def __post_init__(self) -> None:
        interlock_id = str(self.interlock_id).strip()
        if not interlock_id:
            raise ValueError("interlock_id cannot be empty.")
        inputs = tuple(str(name).strip() for name in self.required_inputs)
        if not inputs:
            raise ValueError("Control interlocks require at least one configured input; empty interlocks fail closed.")
        if any(not name for name in inputs) or len(set(inputs)) != len(inputs):
            raise ValueError("required_inputs must contain unique non-empty names.")
        condition = str(self.condition).strip()
        quality_policy = str(self.quality_policy).strip()
        if condition not in SUPPORTED_INTERLOCK_CONDITIONS:
            raise ValueError(
                f"Unsupported interlock condition {condition!r}; supported values: "
                f"{', '.join(sorted(SUPPORTED_INTERLOCK_CONDITIONS))}."
            )
        if quality_policy not in SUPPORTED_INTERLOCK_QUALITY_POLICIES:
            raise ValueError(
                f"Unsupported interlock quality_policy {quality_policy!r}; supported values: "
                f"{', '.join(sorted(SUPPORTED_INTERLOCK_QUALITY_POLICIES))}."
            )
        object.__setattr__(self, "interlock_id", interlock_id)
        object.__setattr__(self, "required_inputs", inputs)
        object.__setattr__(self, "condition", condition)
        object.__setattr__(self, "quality_policy", quality_policy)

    def evaluate(
        self,
        inputs: Mapping[str, Any],
        simulation_time: float,
        *,
        timestamp_domain: str | None = None,
    ) -> InterlockResult:
        try:
            current_time = float(simulation_time)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("simulation_time must be finite.") from exc
        if not isfinite(current_time):
            raise ValueError("simulation_time must be finite.")
        if not isinstance(inputs, Mapping):
            return InterlockResult(
                False,
                f"Interlock '{self.interlock_id}' blocked: inputs must be a mapping.",
                SignalQuality.INVALID,
            )

        blocked: list[str] = []
        def source_identities(names: tuple[str, ...]) -> tuple[tuple[str, str, str, str], ...]:
            identities = []
            for input_name in names:
                signal = inputs.get(input_name)
                identity = signal.get("source_identity") if isinstance(signal, Mapping) else None
                if isinstance(identity, (tuple, list)) and len(identity) == 4:
                    identities.append(tuple(str(part) for part in identity))
            return tuple(identities)
        for name in self.required_inputs:
            if name not in inputs:
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' blocked: required input '{name}' is missing.",
                    SignalQuality.MISSING,
                    (name,),
                    source_identities((name,)),
                )
            signal = inputs[name]
            if not isinstance(signal, Mapping):
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' is malformed; "
                    "expected a mapping with 'value' and 'quality'.",
                    SignalQuality.INVALID,
                    (name,),
                )
            if "quality" not in signal:
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' has no quality marker.",
                    SignalQuality.MISSING,
                    (name,),
                )
            raw_quality = signal["quality"]
            try:
                quality = SignalQuality(raw_quality)
            except (ValueError, TypeError):
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' has unsupported quality "
                    f"{raw_quality!r}; expected one of "
                    f"{', '.join(item.value for item in SignalQuality)}.",
                    SignalQuality.INVALID,
                    (name,),
                )
            if quality is not SignalQuality.VALID:
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' quality is {quality.value}.",
                    quality,
                    (name,),
                    source_identities((name,)),
                )
            if "value" not in signal:
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' has no value.",
                    SignalQuality.MISSING,
                    (name,),
                )
            if "timestamp" not in signal:
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' has no timestamp; freshness cannot be established.",
                    SignalQuality.MISSING,
                    (name,),
                )
            try:
                timestamp = float(signal["timestamp"])
            except (TypeError, ValueError, OverflowError):
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' has an invalid timestamp.",
                    SignalQuality.INVALID,
                    (name,),
                )
            if not isfinite(timestamp):
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' timestamp must be finite.",
                    SignalQuality.INVALID,
                    (name,),
                )
            if timestamp > current_time:
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' timestamp is in the future.",
                    SignalQuality.INVALID,
                    (name,),
                )

            # Measurement-backed inputs carry an explicit bounded freshness
            # policy and clock identity. Accept an older sample only while it
            # remains inside that policy and in the exact cycle clock domain.
            if "stale_after" in signal or "timestamp_domain" in signal:
                sample_domain = signal.get("timestamp_domain")
                if (
                    not isinstance(timestamp_domain, str)
                    or not timestamp_domain.strip()
                    or sample_domain != timestamp_domain
                ):
                    return InterlockResult(
                        False,
                        f"Interlock '{self.interlock_id}' input '{name}' has an absent or mismatched timestamp domain.",
                        SignalQuality.STALE,
                        (name,),
                    )
                stale_after = signal.get("stale_after")
                if (
                    isinstance(stale_after, bool)
                    or not isinstance(stale_after, (int, float))
                    or not isfinite(stale_after)
                    or stale_after < 0
                ):
                    return InterlockResult(
                        False,
                        f"Interlock '{self.interlock_id}' input '{name}' has no valid freshness ceiling.",
                        SignalQuality.STALE,
                        (name,),
                    )
                if current_time - timestamp > stale_after:
                    return InterlockResult(
                        False,
                        f"Interlock '{self.interlock_id}' input '{name}' is stale.",
                        SignalQuality.STALE,
                        (name,),
                    )
            elif timestamp != current_time:
                # Preserve the legacy same-cycle contract for non-measurement
                # envelopes that do not carry a bounded freshness policy.
                return InterlockResult(
                    False,
                    f"Interlock '{self.interlock_id}' input '{name}' is not fresh for simulation time {current_time!r}.",
                    SignalQuality.STALE,
                    (name,),
                )
            if signal["value"] is not True:
                blocked.append(name)

        if blocked:
            return InterlockResult(
                False,
                f"Interlock '{self.interlock_id}' blocked by: {', '.join(blocked)}.",
                SignalQuality.VALID,
                tuple(blocked),
                source_identities(tuple(blocked)),
            )
        return InterlockResult(True, f"Interlock '{self.interlock_id}' permissive.", SignalQuality.VALID)


__all__ = [
    "ControlInterlock",
    "InterlockResult",
    "SignalQuality",
    "SUPPORTED_INTERLOCK_CONDITIONS",
    "SUPPORTED_INTERLOCK_QUALITY_POLICIES",
]
