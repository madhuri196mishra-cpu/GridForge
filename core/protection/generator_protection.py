"""Generator ANSI 32 reverse-power and ANSI 24 V/Hz relay algorithms.

Both algorithms consume Application-validated RelayInput snapshots and
produce ProtectionDecision values only. The canonical catalog exposes them
as IMPLEMENTED after explicit settings/input contracts and Application-side
source, terminal, polarity and commissioning validation. Relay evaluation
never operates equipment directly; authorized action remains Application-owned.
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


def _finite_number(value: Any, name: str, *, positive: bool = False, non_negative: bool = False) -> float:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be numeric, not boolean.")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be numeric.") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite.")
    if positive and result <= 0.0:
        raise ValueError(f"{name} must be positive.")
    if non_negative and result < 0.0:
        raise ValueError(f"{name} cannot be negative.")
    return result


def _required_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _validate_polarity(value: Any, name: str) -> int:
    if isinstance(value, bool) or value not in (-1, 1):
        raise ValueError(f"{name} must be explicitly configured as -1 or +1.")
    return int(value)


@dataclass(frozen=True, slots=True)
class ReversePowerSettings:
    """Explicit ANSI 32 generator and measurement contract.

    Power is signed in watts after MeasurementChannel scale/polarity. Positive
    power must mean generator-to-grid export. The rated active-power base and
    all source identities are explicit; no generator or CT/PT basis is inferred.
    """

    generator_id: str
    terminal_id: str
    terminal_role: str
    instrument_id: str
    rated_active_power_w: float
    pickup_pu: float
    dropout_pu: float
    operating_delay_seconds: float
    max_sample_gap_seconds: float
    positive_power_direction: str
    expected_channel_polarity: int

    def __post_init__(self) -> None:
        for name in ("generator_id", "terminal_id", "terminal_role", "instrument_id"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if self.positive_power_direction != "GENERATOR_TO_GRID":
            raise ValueError("ANSI 32 requires the explicit GENERATOR_TO_GRID positive-power convention.")
        object.__setattr__(self, "rated_active_power_w", _finite_number(self.rated_active_power_w, "rated_active_power_w", positive=True))
        pickup = _finite_number(self.pickup_pu, "pickup_pu", positive=True)
        dropout = _finite_number(self.dropout_pu, "dropout_pu", non_negative=True)
        if dropout >= pickup:
            raise ValueError("ANSI 32 dropout_pu must be lower than pickup_pu.")
        object.__setattr__(self, "pickup_pu", pickup)
        object.__setattr__(self, "dropout_pu", dropout)
        object.__setattr__(self, "operating_delay_seconds", _finite_number(self.operating_delay_seconds, "operating_delay_seconds", non_negative=True))
        object.__setattr__(self, "max_sample_gap_seconds", _finite_number(self.max_sample_gap_seconds, "max_sample_gap_seconds", positive=True))
        object.__setattr__(self, "expected_channel_polarity", _validate_polarity(self.expected_channel_polarity, "expected_channel_polarity"))


@dataclass(frozen=True, slots=True)
class VoltsPerHertzSettings:
    """Explicit ANSI 24 generator, voltage-basis and frequency contract.

    rated_voltage_v must use the same phase basis as voltage_phase. The voltage
    and frequency channels must originate from the same generator terminal and
    provide coherent, Application-validated samples. OEM withstand curves,
    accumulated damage, startup supervision and reset policy remain follow-on
    work; this class is not exposed as an operational setting contract.
    """

    generator_id: str
    terminal_id: str
    terminal_role: str
    voltage_instrument_id: str
    frequency_source_id: str
    voltage_phase: str
    voltage_channel_polarity: int
    rated_voltage_v: float
    rated_frequency_hz: float
    pickup_pu: float
    dropout_pu: float
    operating_delay_seconds: float
    max_sample_gap_seconds: float
    max_sample_skew_seconds: float = 0.0

    def __post_init__(self) -> None:
        for name in (
            "generator_id", "terminal_id", "terminal_role",
            "voltage_instrument_id", "frequency_source_id", "voltage_phase",
        ):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        allowed_phases = {"A", "B", "C", "AB", "BC", "CA", "POSITIVE_SEQUENCE"}
        if self.voltage_phase.upper() not in allowed_phases:
            raise ValueError("ANSI 24 voltage_phase must identify one supported phase or positive-sequence basis.")
        object.__setattr__(self, "voltage_phase", self.voltage_phase.upper())
        object.__setattr__(self, "voltage_channel_polarity", _validate_polarity(self.voltage_channel_polarity, "voltage_channel_polarity"))
        object.__setattr__(self, "rated_voltage_v", _finite_number(self.rated_voltage_v, "rated_voltage_v", positive=True))
        object.__setattr__(self, "rated_frequency_hz", _finite_number(self.rated_frequency_hz, "rated_frequency_hz", positive=True))
        pickup = _finite_number(self.pickup_pu, "pickup_pu", positive=True)
        dropout = _finite_number(self.dropout_pu, "dropout_pu", positive=True)
        if pickup <= 1.0:
            raise ValueError("ANSI 24 pickup_pu must be above the rated V/Hz base (1.0 pu).")
        if dropout >= pickup:
            raise ValueError("ANSI 24 dropout_pu must be lower than pickup_pu.")
        object.__setattr__(self, "pickup_pu", pickup)
        object.__setattr__(self, "dropout_pu", dropout)
        object.__setattr__(self, "operating_delay_seconds", _finite_number(self.operating_delay_seconds, "operating_delay_seconds", non_negative=True))
        object.__setattr__(self, "max_sample_gap_seconds", _finite_number(self.max_sample_gap_seconds, "max_sample_gap_seconds", positive=True))
        object.__setattr__(self, "max_sample_skew_seconds", _finite_number(self.max_sample_skew_seconds, "max_sample_skew_seconds", non_negative=True))
        if self.max_sample_skew_seconds >= self.max_sample_gap_seconds:
            raise ValueError("ANSI 24 sample skew tolerance must be smaller than the maximum sample gap.")


@dataclass(frozen=True, slots=True)
class _ValidatedSample:
    value: float
    timestamp: float
    sequence: int
    timestamp_domain: str
    producer_clock_epoch: str


def _read_sample(
    relay_input: RelayInput,
    context: ProtectionContext,
    *,
    name: str,
    allow_complex: bool = False,
) -> _ValidatedSample:
    if not relay_input.available or not relay_input.usable or not relay_input.valid:
        raise ValueError(f"{name} measurement is unavailable, unusable or invalid.")
    raw = relay_input.value
    if isinstance(raw, bool):
        raise ValueError(f"{name} measurement cannot be boolean.")
    if allow_complex:
        if not isinstance(raw, (Real, complex)):
            raise ValueError(f"{name} measurement must be a real value or complex phasor.")
        try:
            phasor = complex(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"{name} measurement must be a real value or complex phasor.") from exc
        if not math.isfinite(phasor.real) or not math.isfinite(phasor.imag):
            raise ValueError(f"{name} phasor must be finite.")
        value = abs(phasor)
    else:
        if not isinstance(raw, Real):
            raise ValueError(f"{name} measurement must be a real numeric scalar.")
        value = _finite_number(raw, f"{name} measurement")
    timestamp = _finite_number(relay_input.timestamp, f"{name} timestamp", non_negative=True)
    if timestamp > context.time:
        raise ValueError(f"{name} sample timestamp is later than Protection evaluation time.")
    domain = _required_text(relay_input.timestamp_domain, f"{name} timestamp_domain")
    raw_producer_clock_epoch = getattr(relay_input, "producer_clock_epoch", None)
    producer_clock_epoch = _required_text(
        raw_producer_clock_epoch, f"{name} producer_clock_epoch",
    )
    if producer_clock_epoch != raw_producer_clock_epoch:
        raise ValueError(f"{name} producer_clock_epoch must be canonical.")
    sequence = relay_input.sample_sequence
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
        raise ValueError(f"{name} sample requires a non-negative integer producer sequence.")
    stale_after = _finite_number(relay_input.stale_after, f"{name} stale_after", non_negative=True)
    if context.time - timestamp > stale_after:
        raise ValueError(f"{name} sample exceeds its declared freshness limit.")
    return _ValidatedSample(value, timestamp, sequence, domain, producer_clock_epoch)


def _validate_terminal(
    relay_input: RelayInput,
    *,
    generator_id: str,
    terminal_id: str,
    terminal_role: str,
    source_id: str,
    polarity: int,
    name: str,
) -> None:
    terminal = relay_input.source_terminal
    if terminal is None:
        raise ValueError(f"{name} source terminal is missing.")
    if getattr(terminal, "equipment_id", None) != generator_id:
        raise ValueError(f"{name} source equipment is not the configured generator.")
    if getattr(terminal, "terminal_role", None) != terminal_role:
        raise ValueError(f"{name} source terminal role does not match the configured generator terminal.")
    if relay_input.source_terminal_id != terminal_id:
        raise ValueError(f"{name} source terminal identity does not match the configured terminal.")
    if relay_input.source_id != source_id:
        raise ValueError(f"{name} source instrument identity does not match the configured instrument.")
    channel_polarity = getattr(relay_input.channel, "polarity", None)
    if isinstance(channel_polarity, bool):
        raise ValueError(f"{name} channel polarity is invalid.")
    try:
        actual_polarity = float(channel_polarity)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} channel polarity is not explicitly available.") from exc
    if not math.isfinite(actual_polarity) or actual_polarity != float(polarity):
        raise ValueError(f"{name} channel polarity does not match the configured reference direction.")


class _TimedGeneratorRelay(RelayBase):
    """Shared, function-local pickup timing with explicit hysteresis and latch."""

    _STATE_PREFIX = "generator_protection"

    def _clear_timing(self) -> None:
        # Measurement loss/inactivity may clear an in-progress timer, but must
        # never clear an operated latch. Only RelayBase.reset() is an explicit
        # reset authority for the function-local latch.
        for key in ("sample", "pickup_started"):
            name = f"{self._STATE_PREFIX}_{key}"
            if self.runtime_has(name):
                self.runtime_remove(name)

    def _advance(
        self,
        *,
        timestamp: float,
        sequences: tuple[int, ...],
        timestamp_domain: str,
        producer_clock_epochs: tuple[str, ...],
        pickup: bool,
        dropout: bool,
        max_sample_gap_seconds: float,
        operating_delay_seconds: float,
    ) -> tuple[str, float]:
        if (
            not isinstance(producer_clock_epochs, tuple)
            or len(producer_clock_epochs) != len(sequences)
            or any(not isinstance(epoch, str) or not epoch or epoch != epoch.strip() for epoch in producer_clock_epochs)
        ):
            raise ValueError("Generator protection requires one canonical authenticated producer clock epoch per input.")
        previous = self.runtime_get(f"{self._STATE_PREFIX}_sample")
        if previous is not None:
            if not isinstance(previous, tuple) or len(previous) != 4:
                raise ValueError("Generator protection timer state lacks authenticated producer clock epoch provenance.")
            previous_time, previous_sequences, previous_domain, previous_epochs = previous
            if producer_clock_epochs != previous_epochs:
                raise ValueError("Generator protection producer clock epoch changed during an operating episode.")
            if timestamp_domain != previous_domain:
                raise ValueError("Generator protection sample clock domain changed during an operating episode.")
            if timestamp <= previous_time or timestamp - previous_time > max_sample_gap_seconds:
                raise ValueError("Generator protection sample time is non-monotonic or exceeds the configured maximum gap.")
            if len(sequences) != len(previous_sequences) or any(
                current != prior + 1 for current, prior in zip(sequences, previous_sequences)
            ):
                raise ValueError("Generator protection producer sequence is duplicate, skipped or non-monotonic.")
        self.runtime_set(f"{self._STATE_PREFIX}_sample", (timestamp, sequences, timestamp_domain, producer_clock_epochs))

        if self.runtime_get(f"{self._STATE_PREFIX}_latched", False):
            started = self.runtime_get(f"{self._STATE_PREFIX}_pickup_started", timestamp)
            return "OPERATED", max(0.0, timestamp - started)

        started = self.runtime_get(f"{self._STATE_PREFIX}_pickup_started")
        if pickup:
            if started is None:
                started = timestamp
                self.runtime_set(f"{self._STATE_PREFIX}_pickup_started", started)
        elif dropout:
            if self.runtime_has(f"{self._STATE_PREFIX}_pickup_started"):
                self.runtime_remove(f"{self._STATE_PREFIX}_pickup_started")
            started = None

        if started is None:
            return "NO_PICKUP", 0.0
        elapsed = max(0.0, timestamp - started)
        if elapsed >= operating_delay_seconds:
            self.runtime_set(f"{self._STATE_PREFIX}_latched", True)
            return "OPERATED", elapsed
        return "PICKUP", elapsed


class ReversePowerRelay(_TimedGeneratorRelay):
    """ANSI 32 signed three-phase reverse-power pickup and delayed decision."""

    FUNCTION_CODE = "32"
    FUNCTION_NAME = "REVERSE POWER"
    ACTIVE_POWER_INPUT = "active_power"
    _STATE_PREFIX = "ansi32"

    def __init__(
        self,
        relay: Any,
        *,
        element_id: str,
        relay_inputs: Mapping[str, RelayInput] | None = None,
        settings: ReversePowerSettings,
        enabled: bool = True,
        blocked: bool = False,
    ) -> None:
        if not isinstance(settings, ReversePowerSettings):
            raise TypeError("settings must be ReversePowerSettings.")
        super().__init__(
            relay=relay, element_id=element_id, function_code=self.FUNCTION_CODE,
            function_name=self.FUNCTION_NAME, relay_inputs=relay_inputs,
            settings={name: getattr(settings, name) for name in settings.__dataclass_fields__},
            enabled=enabled, blocked=blocked,
        )
        self._settings_32 = settings
        self.require_inputs(self.ACTIVE_POWER_INPUT)

    def evaluate(self, context: ProtectionContext) -> ProtectionDecision:
        timestamp = getattr(context, "time", None)
        if not isinstance(context, ProtectionContext):
            self._clear_timing()
            return self.invalid_decision(reason="ANSI 32 requires a valid ProtectionContext.")
        if not self.operational:
            self._clear_timing()
            return self.no_operation(reason="ANSI 32 function, relay or static supervision is not operational.", timestamp=timestamp)
        try:
            source = self.get_input(self.ACTIVE_POWER_INPUT)
            power_unit = str(source.unit).strip().upper()
            power_factors = {"W": 1.0, "KW": 1_000.0, "MW": 1_000_000.0}
            if power_unit not in power_factors or getattr(source.signal_type, "value", None) != "POWER" or getattr(source.phase, "value", None) != "THREE_PHASE":
                raise ValueError("ANSI 32 requires a signed THREE_PHASE POWER channel in W, kW or MW.")
            _validate_terminal(
                source, generator_id=self._settings_32.generator_id,
                terminal_id=self._settings_32.terminal_id,
                terminal_role=self._settings_32.terminal_role,
                source_id=self._settings_32.instrument_id,
                polarity=self._settings_32.expected_channel_polarity,
                name="active power",
            )
            sample = _read_sample(source, context, name="active power")
            active_power_w = sample.value * power_factors[power_unit]
            power_pu = active_power_w / self._settings_32.rated_active_power_w
            if not math.isfinite(power_pu):
                raise ValueError("ANSI 32 per-unit active power is non-finite.")
            status, elapsed = self._advance(
                timestamp=sample.timestamp, sequences=(sample.sequence,),
                timestamp_domain=sample.timestamp_domain,
                producer_clock_epochs=(sample.producer_clock_epoch,),
                pickup=power_pu <= -self._settings_32.pickup_pu,
                dropout=power_pu >= -self._settings_32.dropout_pu,
                max_sample_gap_seconds=self._settings_32.max_sample_gap_seconds,
                operating_delay_seconds=self._settings_32.operating_delay_seconds,
            )
        except (TypeError, ValueError, AttributeError, KeyError, OverflowError) as exc:
            self._clear_timing()
            return self.invalid_decision(
                reason=f"ANSI 32 rejected reverse-power evidence: {exc}",
                timestamp=timestamp,
                metadata={"input": self.ACTIVE_POWER_INPUT, "operating_enabled": False},
            )
        metadata = {
            "active_power_w": active_power_w,
            "active_power_source_value": sample.value,
            "active_power_source_unit": power_unit,
            "rated_active_power_w": self._settings_32.rated_active_power_w,
            "active_power_pu": power_pu,
            "reverse_power_pickup_pu": self._settings_32.pickup_pu,
            "reverse_power_dropout_pu": self._settings_32.dropout_pu,
            "positive_power_direction": self._settings_32.positive_power_direction,
            "timestamp_domain": sample.timestamp_domain,
            "producer_clock_epoch": sample.producer_clock_epoch,
            "sample_sequence": sample.sequence,
            "generator_id": self._settings_32.generator_id,
            "terminal_id": self._settings_32.terminal_id,
            "operating_elapsed_seconds": elapsed,
            "partial_function": False,
        }
        if status == "OPERATED":
            return self.trip_decision(reason="ANSI 32 reverse-power pickup persisted for the configured delay.", timestamp=sample.timestamp, operating_time=elapsed, metadata=metadata)
        if status == "PICKUP":
            return self.pickup_decision(reason="ANSI 32 reverse-power pickup is present; operating delay is timing.", timestamp=sample.timestamp, operating_time=elapsed, metadata=metadata)
        return self.no_operation(reason="Generator active power is outside the ANSI 32 reverse-power pickup region.", timestamp=sample.timestamp, metadata=metadata)


class VoltsPerHertzRelay(_TimedGeneratorRelay):
    """ANSI 24 V/Hz ratio pickup and delayed decision using coherent samples."""

    FUNCTION_CODE = "24"
    FUNCTION_NAME = "VOLTS-PER-HERTZ OVEREXCITATION"
    VOLTAGE_INPUT = "voltage"
    FREQUENCY_INPUT = "frequency"
    _STATE_PREFIX = "ansi24"

    def __init__(
        self,
        relay: Any,
        *,
        element_id: str,
        relay_inputs: Mapping[str, RelayInput] | None = None,
        settings: VoltsPerHertzSettings,
        enabled: bool = True,
        blocked: bool = False,
    ) -> None:
        if not isinstance(settings, VoltsPerHertzSettings):
            raise TypeError("settings must be VoltsPerHertzSettings.")
        super().__init__(
            relay=relay, element_id=element_id, function_code=self.FUNCTION_CODE,
            function_name=self.FUNCTION_NAME, relay_inputs=relay_inputs,
            settings={name: getattr(settings, name) for name in settings.__dataclass_fields__},
            enabled=enabled, blocked=blocked,
        )
        self._settings_24 = settings
        self.require_inputs(self.VOLTAGE_INPUT, self.FREQUENCY_INPUT)

    def evaluate(self, context: ProtectionContext) -> ProtectionDecision:
        timestamp = None if context is None else context.time
        if not isinstance(context, ProtectionContext):
            self._clear_timing()
            return self.invalid_decision(reason="ANSI 24 requires a valid ProtectionContext.")
        if not self.operational:
            self._clear_timing()
            return self.no_operation(reason="ANSI 24 function, relay or static supervision is not operational.", timestamp=timestamp)
        try:
            voltage_input = self.get_input(self.VOLTAGE_INPUT)
            frequency_input = self.get_input(self.FREQUENCY_INPUT)
            voltage_unit = str(voltage_input.unit).strip().upper()
            if getattr(voltage_input.signal_type, "value", None) != "VOLTAGE" or voltage_unit not in {"V", "KV"}:
                raise ValueError("ANSI 24 voltage input must be a VOLTAGE channel in V or kV.")
            if getattr(voltage_input.phase, "value", None) != self._settings_24.voltage_phase:
                raise ValueError("ANSI 24 voltage phase/basis does not match its configured phase.")
            if getattr(frequency_input.signal_type, "value", None) != "FREQUENCY" or str(frequency_input.unit).strip().upper() != "HZ":
                raise ValueError("ANSI 24 frequency input must be a FREQUENCY channel in Hz.")
            if getattr(frequency_input.phase, "value", None) != "NONE":
                raise ValueError("ANSI 24 frequency input must use the NONE phase designation.")
            _validate_terminal(
                voltage_input, generator_id=self._settings_24.generator_id,
                terminal_id=self._settings_24.terminal_id,
                terminal_role=self._settings_24.terminal_role,
                source_id=self._settings_24.voltage_instrument_id,
                polarity=self._settings_24.voltage_channel_polarity,
                name="voltage",
            )
            frequency_terminal = frequency_input.source_terminal
            if (
                frequency_terminal is None
                or getattr(frequency_terminal, "equipment_id", None) != self._settings_24.generator_id
                or getattr(frequency_terminal, "terminal_role", None) != self._settings_24.terminal_role
                or frequency_input.source_terminal_id != self._settings_24.terminal_id
                or frequency_input.source_id != self._settings_24.frequency_source_id
            ):
                raise ValueError("ANSI 24 frequency source is not bound to the configured generator terminal/source.")
            voltage = _read_sample(voltage_input, context, name="voltage", allow_complex=True)
            frequency = _read_sample(frequency_input, context, name="frequency")
            if voltage.timestamp_domain != frequency.timestamp_domain:
                raise ValueError("ANSI 24 voltage/frequency timestamp domains do not match.")
            skew = abs(voltage.timestamp - frequency.timestamp)
            if skew > self._settings_24.max_sample_skew_seconds:
                raise ValueError("ANSI 24 voltage/frequency samples exceed the configured coherence skew.")
            sample_time = min(voltage.timestamp, frequency.timestamp)
            voltage_v = voltage.value * (1000.0 if voltage_unit == "KV" else 1.0)
            if frequency.value <= 0.0:
                raise ValueError("ANSI 24 frequency must be greater than zero.")
            v_per_hz_pu = (voltage_v / self._settings_24.rated_voltage_v) / (
                frequency.value / self._settings_24.rated_frequency_hz
            )
            if not math.isfinite(v_per_hz_pu):
                raise ValueError("ANSI 24 V/Hz ratio is non-finite.")
            status, elapsed = self._advance(
                timestamp=sample_time,
                sequences=(voltage.sequence, frequency.sequence),
                timestamp_domain=voltage.timestamp_domain,
                producer_clock_epochs=(voltage.producer_clock_epoch, frequency.producer_clock_epoch),
                pickup=v_per_hz_pu >= self._settings_24.pickup_pu,
                dropout=v_per_hz_pu <= self._settings_24.dropout_pu,
                max_sample_gap_seconds=self._settings_24.max_sample_gap_seconds,
                operating_delay_seconds=self._settings_24.operating_delay_seconds,
            )
        except (TypeError, ValueError, AttributeError, KeyError, OverflowError) as exc:
            self._clear_timing()
            return self.invalid_decision(
                reason=f"ANSI 24 rejected V/Hz evidence: {exc}",
                timestamp=timestamp,
                metadata={"inputs": (self.VOLTAGE_INPUT, self.FREQUENCY_INPUT), "operating_enabled": False},
            )
        metadata = {
            "voltage_v": voltage_v,
            "frequency_hz": frequency.value,
            "rated_voltage_v": self._settings_24.rated_voltage_v,
            "rated_frequency_hz": self._settings_24.rated_frequency_hz,
            "volts_per_hertz_pu": v_per_hz_pu,
            "pickup_pu": self._settings_24.pickup_pu,
            "dropout_pu": self._settings_24.dropout_pu,
            "voltage_channel_id": voltage_input.channel_id,
            "frequency_channel_id": frequency_input.channel_id,
            "timestamp_domain": voltage.timestamp_domain,
            "voltage_sample_sequence": voltage.sequence,
            "frequency_sample_sequence": frequency.sequence,
            "voltage_producer_clock_epoch": voltage.producer_clock_epoch,
            "frequency_producer_clock_epoch": frequency.producer_clock_epoch,
            "generator_id": self._settings_24.generator_id,
            "terminal_id": self._settings_24.terminal_id,
            "operating_elapsed_seconds": elapsed,
            "partial_function": False,
        }
        if status == "OPERATED":
            return self.trip_decision(reason="ANSI 24 V/Hz pickup persisted for the configured delay.", timestamp=sample_time, operating_time=elapsed, metadata=metadata)
        if status == "PICKUP":
            return self.pickup_decision(reason="ANSI 24 V/Hz pickup is present; operating delay is timing.", timestamp=sample_time, operating_time=elapsed, metadata=metadata)
        return self.no_operation(reason="Generator V/Hz ratio is outside the ANSI 24 pickup region.", timestamp=sample_time, metadata=metadata)

    def _inactive_reason(self) -> str:
        if not self.enabled:
            return "ANSI 24 function is disabled."
        if self.blocked:
            return "ANSI 24 function is statically blocked."
        if not bool(getattr(self.relay, "operational", True)):
            return "Authoritative relay is not operational."
        return "ANSI 24 function is not operational."


__all__ = [
    "ReversePowerSettings", "ReversePowerRelay",
    "VoltsPerHertzSettings", "VoltsPerHertzRelay",
]
