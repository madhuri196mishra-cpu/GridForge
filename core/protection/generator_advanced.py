"""Partial generator protection foundations for ANSI 40 and ANSI 78.

These functions consume Application-validated RelayInput snapshots and emit
ProtectionDecision values only. They do not operate breakers. Both remain
PARTIAL until OEM characteristics, commissioning and lifecycle contracts are
accepted by the Application protection configuration service.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from typing import Any, Mapping

from core.protection.context import ProtectionContext
from core.protection.decision import ProtectionDecision
from core.protection.relay_base import RelayBase
from core.protection.relay_input import RelayInput
from core.protection.generator_protection import (
    _finite_number, _required_text, _validate_terminal, _read_sample,
)


@dataclass(frozen=True, slots=True)
class LossOfExcitationSettings:
    generator_id: str
    terminal_id: str
    terminal_role: str
    voltage_instrument_id: str
    current_instrument_id: str
    voltage_phase: str
    voltage_polarity: int
    current_polarity: int
    rated_voltage_v: float
    rated_current_a: float
    zone1_center_r_ohm: float
    zone1_center_x_ohm: float
    zone1_radius_ohm: float
    zone2_center_r_ohm: float
    zone2_center_x_ohm: float
    zone2_radius_ohm: float
    zone1_delay_seconds: float
    zone2_delay_seconds: float
    max_sample_gap_seconds: float

    def __post_init__(self) -> None:
        for name in ("generator_id", "terminal_id", "terminal_role",
                     "voltage_instrument_id", "current_instrument_id", "voltage_phase"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if self.voltage_phase.upper() not in {"A", "B", "C", "POSITIVE_SEQUENCE"}:
            raise ValueError("ANSI 40 requires phase A/B/C or positive-sequence voltage.")
        object.__setattr__(self, "voltage_phase", self.voltage_phase.upper())
        for name in ("voltage_polarity", "current_polarity"):
            value = getattr(self, name)
            if isinstance(value, bool) or value not in (-1, 1):
                raise ValueError(f"{name} must be explicitly configured as -1 or +1.")
            object.__setattr__(self, name, int(value))
        for name in ("rated_voltage_v", "rated_current_a", "zone1_radius_ohm",
                     "zone2_radius_ohm", "max_sample_gap_seconds"):
            object.__setattr__(self, name, _finite_number(getattr(self, name), name, positive=True))
        for name in ("zone1_center_r_ohm", "zone1_center_x_ohm",
                     "zone2_center_r_ohm", "zone2_center_x_ohm"):
            object.__setattr__(self, name, _finite_number(getattr(self, name), name))
        for name in ("zone1_delay_seconds", "zone2_delay_seconds"):
            object.__setattr__(self, name, _finite_number(getattr(self, name), name, non_negative=True))
        if self.zone2_radius_ohm <= self.zone1_radius_ohm:
            raise ValueError("ANSI 40 zone 2 must not be smaller than zone 1.")


class LossOfExcitationRelay(RelayBase):
    """ANSI 40 impedance-circle foundation with two independently timed zones."""
    FUNCTION_CODE = "40"
    FUNCTION_NAME = "LOSS OF EXCITATION"
    VOLTAGE_INPUT = "voltage"
    CURRENT_INPUT = "current"

    def __init__(self, relay: Any, *, element_id: str,
                 relay_inputs: Mapping[str, RelayInput] | None = None,
                 settings: LossOfExcitationSettings, enabled: bool = True,
                 blocked: bool = False) -> None:
        if not isinstance(settings, LossOfExcitationSettings):
            raise TypeError("settings must be LossOfExcitationSettings.")
        super().__init__(relay=relay, element_id=element_id, function_code="40",
                         function_name=self.FUNCTION_NAME, relay_inputs=relay_inputs,
                         settings={k: getattr(settings, k) for k in settings.__dataclass_fields__},
                         enabled=enabled, blocked=blocked)
        self._settings_40 = settings
        self.require_inputs(self.VOLTAGE_INPUT, self.CURRENT_INPUT)

    def evaluate(self, context: ProtectionContext) -> ProtectionDecision:
        timestamp = getattr(context, "time", None)
        if not isinstance(context, ProtectionContext):
            return self.invalid_decision(reason="ANSI 40 requires ProtectionContext.")
        if not self.operational:
            return self.no_operation(reason="ANSI 40 is disabled or statically blocked.", timestamp=timestamp)
        try:
            v_in, i_in = self.get_input(self.VOLTAGE_INPUT), self.get_input(self.CURRENT_INPUT)
            if getattr(v_in.signal_type, "value", None) != "VOLTAGE" or str(v_in.unit).upper() not in {"V", "KV"}:
                raise ValueError("ANSI 40 voltage input must be VOLTAGE in V or kV.")
            if getattr(i_in.signal_type, "value", None) != "CURRENT" or str(i_in.unit).upper() != "A":
                raise ValueError("ANSI 40 current input must be CURRENT in A.")
            if getattr(i_in.phase, "value", None) != self._settings_40.voltage_phase:
                raise ValueError("ANSI 40 current and voltage phase bases must match.")
            if getattr(v_in.phase, "value", None) != self._settings_40.voltage_phase:
                raise ValueError("ANSI 40 voltage phase does not match the configured phase.")
            _validate_terminal(v_in, generator_id=self._settings_40.generator_id,
                terminal_id=self._settings_40.terminal_id, terminal_role=self._settings_40.terminal_role,
                source_id=self._settings_40.voltage_instrument_id,
                polarity=self._settings_40.voltage_polarity, name="voltage")
            _validate_terminal(i_in, generator_id=self._settings_40.generator_id,
                terminal_id=self._settings_40.terminal_id, terminal_role=self._settings_40.terminal_role,
                source_id=self._settings_40.current_instrument_id,
                polarity=self._settings_40.current_polarity, name="current")
            v = _read_sample(v_in, context, name="voltage", allow_complex=True)
            i = _read_sample(i_in, context, name="current", allow_complex=True)
            if v.timestamp_domain != i.timestamp_domain:
                raise ValueError("ANSI 40 voltage/current clock domains differ.")
            if abs(v.timestamp - i.timestamp) > 0.02:
                raise ValueError("ANSI 40 voltage/current samples are not coherent.")
            voltage = complex(v_in.value) * (1000.0 if str(v_in.unit).upper() == "KV" else 1.0)
            current = complex(i_in.value)
            if abs(current) <= 1e-12:
                raise ValueError("ANSI 40 current magnitude is too small for impedance evaluation.")
            z = voltage / current
            if not math.isfinite(z.real) or not math.isfinite(z.imag):
                raise ValueError("ANSI 40 impedance is non-finite.")
            s = self._settings_40
            if self.runtime_get("ansi40_operated", False):
                return self.trip_decision(reason="ANSI 40 remains latched until explicit function reset.", timestamp=now,
                    metadata={"impedance_r_ohm": z.real, "impedance_x_ohm": z.imag, "latched": True})
            d1 = math.hypot(z.real-s.zone1_center_r_ohm, z.imag-s.zone1_center_x_ohm)
            d2 = math.hypot(z.real-s.zone2_center_r_ohm, z.imag-s.zone2_center_x_ohm)
            zone = 1 if d1 <= s.zone1_radius_ohm else (2 if d2 <= s.zone2_radius_ohm else 0)
            now = min(v.timestamp, i.timestamp)
            prior = self.runtime_get("ansi40_sample")
            if prior is not None and (now <= prior[0] or now-prior[0] > s.max_sample_gap_seconds):
                raise ValueError("ANSI 40 sample clock is non-monotonic or has an excessive gap.")
            self.runtime_set("ansi40_sample", (now, v.sequence, i.sequence))
            if zone == 0:
                self.runtime_remove("ansi40_zone1_since") if self.runtime_has("ansi40_zone1_since") else None
                self.runtime_remove("ansi40_zone2_since") if self.runtime_has("ansi40_zone2_since") else None
                return self.no_operation(reason="Impedance is outside configured ANSI 40 zones.", timestamp=now,
                    metadata={"impedance_r_ohm": z.real, "impedance_x_ohm": z.imag, "zone": 0})
            key = f"ansi40_zone{zone}_since"
            started = self.runtime_get(key, now)
            self.runtime_set(key, started)
            delay = s.zone1_delay_seconds if zone == 1 else s.zone2_delay_seconds
            elapsed = now-started
            meta = {"impedance_r_ohm": z.real, "impedance_x_ohm": z.imag,
                    "zone": zone, "elapsed_seconds": elapsed, "partial_function": True}
            if elapsed >= delay:
                self.runtime_set("ansi40_operated", True)
                return self.trip_decision(reason=f"ANSI 40 zone {zone} impedance pickup persisted for its configured delay.",
                                          timestamp=now, operating_time=elapsed, metadata=meta)
            return self.pickup_decision(reason=f"ANSI 40 zone {zone} pickup is timing.", timestamp=now,
                                        operating_time=elapsed, metadata=meta)
        except (TypeError, ValueError, AttributeError, KeyError, OverflowError, ZeroDivisionError) as exc:
            for key in ("ansi40_zone1_since", "ansi40_zone2_since"):
                if self.runtime_has(key):
                    self.runtime_remove(key)
            return self.invalid_decision(reason=f"ANSI 40 rejected impedance evidence: {exc}",
                                         timestamp=timestamp, metadata={"operating_enabled": False})


@dataclass(frozen=True, slots=True)
class OutOfStepSettings:
    generator_id: str
    terminal_id: str
    terminal_role: str
    voltage_instrument_id: str
    current_instrument_id: str
    voltage_polarity: int
    current_polarity: int
    outer_blinder_r_ohm: float
    inner_blinder_r_ohm: float
    x_min_ohm: float
    x_max_ohm: float
    transit_delay_seconds: float
    max_sample_gap_seconds: float

    def __post_init__(self) -> None:
        for name in ("generator_id", "terminal_id", "terminal_role",
                     "voltage_instrument_id", "current_instrument_id"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        for name in ("voltage_polarity", "current_polarity"):
            value = getattr(self, name)
            if isinstance(value, bool) or value not in (-1, 1):
                raise ValueError(f"{name} must be explicitly configured as -1 or +1.")
            object.__setattr__(self, name, int(value))
        for name in ("outer_blinder_r_ohm", "inner_blinder_r_ohm", "max_sample_gap_seconds"):
            object.__setattr__(self, name, _finite_number(getattr(self, name), name, positive=True))
        for name in ("x_min_ohm", "x_max_ohm"):
            object.__setattr__(self, name, _finite_number(getattr(self, name), name))
        object.__setattr__(self, "transit_delay_seconds",
                           _finite_number(self.transit_delay_seconds, "transit_delay_seconds", non_negative=True))
        if self.inner_blinder_r_ohm >= self.outer_blinder_r_ohm:
            raise ValueError("ANSI 78 inner blinder must be closer to zero than the outer blinder.")
        if self.x_min_ohm >= self.x_max_ohm:
            raise ValueError("ANSI 78 X window must have positive width.")


class OutOfStepRelay(RelayBase):
    """ANSI 78 double-blinder impedance-trajectory foundation.

    Operation requires a coherent, monotonic trajectory crossing both
    configured R blinders inside the configured X window; simple steady-state
    entry into a distance zone is not sufficient.
    """
    FUNCTION_CODE = "78"
    FUNCTION_NAME = "OUT-OF-STEP / POLE-SLIP"
    VOLTAGE_INPUT = "voltage"
    CURRENT_INPUT = "current"

    def __init__(self, relay: Any, *, element_id: str,
                 relay_inputs: Mapping[str, RelayInput] | None = None,
                 settings: OutOfStepSettings, enabled: bool = True,
                 blocked: bool = False) -> None:
        if not isinstance(settings, OutOfStepSettings):
            raise TypeError("settings must be OutOfStepSettings.")
        super().__init__(relay=relay, element_id=element_id, function_code="78",
                         function_name=self.FUNCTION_NAME, relay_inputs=relay_inputs,
                         settings={k: getattr(settings, k) for k in settings.__dataclass_fields__},
                         enabled=enabled, blocked=blocked)
        self._settings_78 = settings
        self.require_inputs(self.VOLTAGE_INPUT, self.CURRENT_INPUT)

    def evaluate(self, context: ProtectionContext) -> ProtectionDecision:
        timestamp = getattr(context, "time", None)
        if not isinstance(context, ProtectionContext):
            return self.invalid_decision(reason="ANSI 78 requires ProtectionContext.")
        if not self.operational:
            return self.no_operation(reason="ANSI 78 is disabled or statically blocked.", timestamp=timestamp)
        try:
            v_in, i_in = self.get_input(self.VOLTAGE_INPUT), self.get_input(self.CURRENT_INPUT)
            if getattr(v_in.signal_type, "value", None) != "VOLTAGE" or getattr(i_in.signal_type, "value", None) != "CURRENT":
                raise ValueError("ANSI 78 requires voltage and current phasor channels.")
            if str(v_in.unit).upper() not in {"V", "KV"} or str(i_in.unit).upper() != "A":
                raise ValueError("ANSI 78 requires voltage in V/kV and current in A.")
            if getattr(v_in.phase, "value", None) != getattr(i_in.phase, "value", None):
                raise ValueError("ANSI 78 voltage/current phase bases must match.")
            _validate_terminal(v_in, generator_id=self._settings_78.generator_id,
                terminal_id=self._settings_78.terminal_id, terminal_role=self._settings_78.terminal_role,
                source_id=self._settings_78.voltage_instrument_id,
                polarity=self._settings_78.voltage_polarity, name="voltage")
            _validate_terminal(i_in, generator_id=self._settings_78.generator_id,
                terminal_id=self._settings_78.terminal_id, terminal_role=self._settings_78.terminal_role,
                source_id=self._settings_78.current_instrument_id,
                polarity=self._settings_78.current_polarity, name="current")
            v = _read_sample(v_in, context, name="voltage", allow_complex=True)
            i = _read_sample(i_in, context, name="current", allow_complex=True)
            if v.timestamp_domain != i.timestamp_domain or abs(v.timestamp-i.timestamp) > 0.02:
                raise ValueError("ANSI 78 phasor samples are not coherent.")
            current = complex(i_in.value)
            if abs(current) <= 1e-12:
                raise ValueError("ANSI 78 current magnitude is too small.")
            voltage = complex(v_in.value) * (1000.0 if str(v_in.unit).upper() == "KV" else 1.0)
            z = voltage/current
            if not math.isfinite(z.real) or not math.isfinite(z.imag):
                raise ValueError("ANSI 78 impedance is non-finite.")
            now = min(v.timestamp, i.timestamp)
            s = self._settings_78
            if self.runtime_get("ansi78_operated", False):
                return self.trip_decision(reason="ANSI 78 remains latched until explicit function reset.", timestamp=now,
                    metadata={"impedance_r_ohm": z.real, "impedance_x_ohm": z.imag, "latched": True})
            previous = self.runtime_get("ansi78_previous")
            if previous is not None:
                pt, pr, px, pseq = previous
                if now <= pt or now-pt > s.max_sample_gap_seconds:
                    raise ValueError("ANSI 78 sample clock is non-monotonic or has an excessive gap.")
                if v.sequence != pseq[0]+1 or i.sequence != pseq[1]+1:
                    raise ValueError("ANSI 78 phasor sample sequence is discontinuous.")
                in_window = s.x_min_ohm <= z.imag <= s.x_max_ohm and s.x_min_ohm <= px <= s.x_max_ohm
                crossed_outer = (pr < -s.outer_blinder_r_ohm and z.real >= -s.outer_blinder_r_ohm) or (pr > s.outer_blinder_r_ohm and z.real <= s.outer_blinder_r_ohm)
                crossed_inner = (abs(pr) > s.inner_blinder_r_ohm and abs(z.real) <= s.inner_blinder_r_ohm)
                if in_window and crossed_outer:
                    self.runtime_set("ansi78_outer_crossing", now)
                if in_window and crossed_inner and self.runtime_has("ansi78_outer_crossing"):
                    started = self.runtime_get("ansi78_outer_crossing")
                    elapsed = now-started
                    if elapsed >= s.transit_delay_seconds:
                        self.runtime_set("ansi78_operated", True)
                        return self.trip_decision(reason="ANSI 78 impedance trajectory crossed the configured outer and inner blinders.",
                            timestamp=now, operating_time=elapsed,
                            metadata={"impedance_r_ohm": z.real, "impedance_x_ohm": z.imag,
                                      "outer_to_inner_transit_seconds": elapsed, "partial_function": True})
                    return self.pickup_decision(reason="ANSI 78 blinder transit is timing.", timestamp=now,
                        operating_time=elapsed, metadata={"impedance_r_ohm": z.real, "impedance_x_ohm": z.imag,
                                                           "outer_to_inner_transit_seconds": elapsed, "partial_function": True})
            self.runtime_set("ansi78_previous", (now, z.real, z.imag, (v.sequence, i.sequence)))
            return self.no_operation(reason="No qualified ANSI 78 double-blinder trajectory is present.",
                timestamp=now, metadata={"impedance_r_ohm": z.real, "impedance_x_ohm": z.imag, "partial_function": True})
        except (TypeError, ValueError, AttributeError, KeyError, OverflowError, ZeroDivisionError) as exc:
            for key in ("ansi78_previous", "ansi78_outer_crossing"):
                if self.runtime_has(key):
                    self.runtime_remove(key)
            return self.invalid_decision(reason=f"ANSI 78 rejected trajectory evidence: {exc}",
                                         timestamp=timestamp, metadata={"operating_enabled": False})


__all__ = ["LossOfExcitationSettings", "LossOfExcitationRelay",
           "OutOfStepSettings", "OutOfStepRelay"]
