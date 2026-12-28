"""Explicit ANSI 64 and 64REF earth-fault protection foundations.

ANSI 64 consumes one explicitly configured residual/earth-fault current.
ANSI 64REF compares phase-residual and neutral CT phasors using independently
declared current directions. Both return decisions only and remain PARTIAL:
time grading, OEM-specific polarization/compensation, and commissioning/
protection-output acceptance are not represented by these foundations.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping

from core.protection.context import ProtectionContext
from core.protection.decision import ProtectionDecision
from core.protection.relay_base import RelayBase
from core.protection.relay_input import RelayInput


def _positive(value: Any, name: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be numeric, not boolean.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be numeric.") from exc
    if not math.isfinite(number) or (number < 0.0 if allow_zero else number <= 0.0):
        raise ValueError(f"{name} must be finite and {'non-negative' if allow_zero else 'positive'}.")
    return number


def _current(relay: RelayBase, input_name: str) -> complex:
    value = getattr(relay.get_input(input_name), "value", None)
    value = value() if callable(value) else value
    if isinstance(value, bool):
        raise TypeError(f"{input_name} cannot be boolean.")
    try:
        phasor = complex(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{input_name} must be a real or complex current phasor.") from exc
    if not math.isfinite(phasor.real) or not math.isfinite(phasor.imag):
        raise ValueError(f"{input_name} must be finite.")
    if not relay.get_input(input_name).usable:
        raise ValueError(f"{input_name} is not a usable measurement.")
    return phasor


@dataclass(frozen=True, slots=True)
class ANSI64Settings:
    pickup_a: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "pickup_a", _positive(self.pickup_a, "pickup_a"))


class ANSI64Relay(RelayBase):
    """ANSI 64 single residual-current earth-fault decision foundation."""
    FUNCTION_CODE = "64"
    FUNCTION_NAME = "Earth-fault protection"
    INPUT = "residual_current"

    def __init__(self, relay: Any, *, element_id: str,
                 relay_inputs: Mapping[str, RelayInput] | None = None,
                 settings: ANSI64Settings, enabled: bool = True,
                 blocked: bool = False) -> None:
        if not isinstance(settings, ANSI64Settings):
            raise TypeError("settings must be ANSI64Settings.")
        super().__init__(relay=relay, element_id=element_id,
                         function_code=self.FUNCTION_CODE, function_name=self.FUNCTION_NAME,
                         relay_inputs=relay_inputs, settings={"pickup_a": settings.pickup_a},
                         enabled=enabled, blocked=blocked)
        self._settings_64 = settings
        self.require_inputs(self.INPUT)

    def evaluate(self, context: ProtectionContext | None = None) -> ProtectionDecision:
        timestamp = None if context is None else context.time
        if not self.operational:
            return self.no_operation(reason="ANSI 64 function is inactive or blocked.", timestamp=timestamp)
        try:
            current = abs(_current(self, self.INPUT))
        except (TypeError, ValueError, AttributeError, KeyError) as exc:
            return self.invalid_decision(reason=f"ANSI 64 input rejected: {exc}",
                                         timestamp=timestamp, metadata={"input": self.INPUT})
        metadata = {"residual_current_a": current, "pickup_a": self._settings_64.pickup_a,
                    "input_contract": "explicit residual current; source mode owned by Application"}
        if current < self._settings_64.pickup_a:
            return self.no_operation(reason="ANSI 64 residual current is below pickup.",
                                     timestamp=timestamp, metadata=metadata)
        return self.trip_decision(reason="ANSI 64 residual-current pickup reached.",
                                  timestamp=timestamp, operating_time=0.0, metadata=metadata)


@dataclass(frozen=True, slots=True)
class ANSI64REFSettings:
    pickup_a: float
    restraint_slope: float
    phase_residual_direction: str
    neutral_current_direction: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "pickup_a", _positive(self.pickup_a, "pickup_a"))
        object.__setattr__(self, "restraint_slope", _positive(self.restraint_slope, "restraint_slope", allow_zero=True))
        for name in ("phase_residual_direction", "neutral_current_direction"):
            direction = getattr(self, name)
            if not isinstance(direction, str) or direction.strip().upper() not in {"INTO_ZONE", "OUT_OF_ZONE"}:
                raise ValueError(f"{name} must explicitly be INTO_ZONE or OUT_OF_ZONE.")
            object.__setattr__(self, name, direction.strip().upper())


class ANSI64REFRelay(RelayBase):
    """ANSI 64REF two-source restricted-earth-fault differential foundation."""
    FUNCTION_CODE = "64REF"
    FUNCTION_NAME = "Restricted earth-fault protection"
    PHASE_INPUT = "phase_residual_current"
    NEUTRAL_INPUT = "neutral_current"

    def __init__(self, relay: Any, *, element_id: str,
                 relay_inputs: Mapping[str, RelayInput] | None = None,
                 settings: ANSI64REFSettings, enabled: bool = True,
                 blocked: bool = False) -> None:
        if not isinstance(settings, ANSI64REFSettings):
            raise TypeError("settings must be ANSI64REFSettings.")
        super().__init__(relay=relay, element_id=element_id,
                         function_code=self.FUNCTION_CODE, function_name=self.FUNCTION_NAME,
                         relay_inputs=relay_inputs,
                         settings={"pickup_a": settings.pickup_a,
                                   "restraint_slope": settings.restraint_slope,
                                   "phase_residual_direction": settings.phase_residual_direction,
                                   "neutral_current_direction": settings.neutral_current_direction},
                         enabled=enabled, blocked=blocked)
        self._settings_64ref = settings
        self.require_inputs(self.PHASE_INPUT, self.NEUTRAL_INPUT)

    def evaluate(self, context: ProtectionContext | None = None) -> ProtectionDecision:
        timestamp = None if context is None else context.time
        if not self.operational:
            return self.no_operation(reason="ANSI 64REF function is inactive or blocked.", timestamp=timestamp)
        try:
            phase = _current(self, self.PHASE_INPUT)
            neutral = _current(self, self.NEUTRAL_INPUT)
            if self._settings_64ref.phase_residual_direction == "OUT_OF_ZONE":
                phase = -phase
            if self._settings_64ref.neutral_current_direction == "OUT_OF_ZONE":
                neutral = -neutral
            operate = abs(phase + neutral)
            restraint = 0.5 * (abs(phase) + abs(neutral))
            threshold = self._settings_64ref.pickup_a + self._settings_64ref.restraint_slope * restraint
        except (TypeError, ValueError, AttributeError, KeyError) as exc:
            return self.invalid_decision(reason=f"ANSI 64REF input rejected: {exc}",
                                         timestamp=timestamp,
                                         metadata={"inputs": (self.PHASE_INPUT, self.NEUTRAL_INPUT)})
        metadata = {"operate_current_a": operate, "restraint_current_a": restraint,
                    "threshold_a": threshold,
                    "phase_residual_direction": self._settings_64ref.phase_residual_direction,
                    "neutral_current_direction": self._settings_64ref.neutral_current_direction,
                    "input_contract": "separate phase-residual and neutral CT currents"}
        if operate <= threshold:
            return self.no_operation(reason="ANSI 64REF differential current is below the biased pickup.",
                                     timestamp=timestamp, metadata=metadata)
        return self.trip_decision(reason="ANSI 64REF differential pickup reached.",
                                  timestamp=timestamp, operating_time=0.0, metadata=metadata)


__all__ = ["ANSI64Settings", "ANSI64Relay", "ANSI64REFSettings", "ANSI64REFRelay"]
