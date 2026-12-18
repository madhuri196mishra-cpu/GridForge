from __future__ import annotations

from types import SimpleNamespace

from core.measurement.measurement_channel import MeasurementPhase, MeasurementSignalType
from core.protection import (
    ProtectionContext,
    ProtectionFactory,
    ProtectionFunctionStatus,
    RelayInput,
    ReversePowerRelay,
    ReversePowerSettings,
    VoltsPerHertzRelay,
    VoltsPerHertzSettings,
    get_protection_function,
)


class _Terminal:
    def __init__(self, equipment_id: str, terminal_role: str, identifier: str) -> None:
        self.equipment_id = equipment_id
        self.terminal_role = terminal_role
        self._identifier = identifier

    def __str__(self) -> str:
        return self._identifier


def _channel(
    *,
    identifier: str,
    value: float | complex,
    signal_type: MeasurementSignalType,
    phase: MeasurementPhase,
    unit: str,
    source_id: str,
    timestamp: float,
    sequence: int,
    terminal: _Terminal | None = None,
    polarity: float = 1.0,
    stale_after: float = 2.0,
):
    terminal = terminal or _Terminal("GEN-1", "GEN", "terminal:GEN-1:GEN")
    return SimpleNamespace(
        id=identifier,
        engineering_value=value,
        available=True,
        is_usable=True,
        is_valid=True,
        signal_type=signal_type,
        phase=phase,
        unit=unit,
        source_id=source_id,
        source_terminal=terminal,
        source_terminal_id=str(terminal),
        polarity=polarity,
        timestamp=timestamp,
        timestamp_domain="simulation",
        sample_sequence=sequence,
        stale_after=stale_after,
    )


def _relay():
    return SimpleNamespace(id="relay-1", operational=True)


def _ansi32_settings() -> ReversePowerSettings:
    return ReversePowerSettings(
        generator_id="GEN-1",
        terminal_id="terminal:GEN-1:GEN",
        terminal_role="GEN",
        instrument_id="power-meter-1",
        rated_active_power_w=1_000_000.0,
        pickup_pu=0.05,
        dropout_pu=0.03,
        operating_delay_seconds=1.0,
        max_sample_gap_seconds=1.5,
        positive_power_direction="GENERATOR_TO_GRID",
        expected_channel_polarity=1,
    )


def _ansi24_settings() -> VoltsPerHertzSettings:
    return VoltsPerHertzSettings(
        generator_id="GEN-1",
        terminal_id="terminal:GEN-1:GEN",
        terminal_role="GEN",
        voltage_instrument_id="pt-1",
        frequency_source_id="frequency-estimator-1",
        voltage_phase="AB",
        voltage_channel_polarity=1,
        rated_voltage_v=11_000.0,
        rated_frequency_hz=50.0,
        pickup_pu=1.05,
        dropout_pu=1.02,
        operating_delay_seconds=1.0,
        max_sample_gap_seconds=1.5,
        max_sample_skew_seconds=0.0,
    )


def test_ansi32_reverse_power_pickup_and_delayed_decision() -> None:
    channel = _channel(
        identifier="power-channel",
        value=-60_000.0,
        signal_type=MeasurementSignalType.POWER,
        phase=MeasurementPhase.THREE_PHASE,
        unit="W",
        source_id="power-meter-1",
        timestamp=10.0,
        sequence=1,
    )
    relay = ReversePowerRelay(
        _relay(), element_id="ansi32-1",
        relay_inputs={"active_power": RelayInput("active_power", channel)},
        settings=_ansi32_settings(),
    )

    first = relay.evaluate(ProtectionContext(time=10.0))
    assert first.valid is True
    assert first.pickup is True
    assert first.trip_request is False

    channel.engineering_value = -60_000.0
    channel.timestamp = 11.0
    channel.sample_sequence = 2
    second = relay.evaluate(ProtectionContext(time=11.0))
    assert second.valid is True
    assert second.trip_request is True
    assert second.metadata["active_power_pu"] == -0.06


def test_ansi32_rejects_mismatched_generator_terminal() -> None:
    terminal = _Terminal("GEN-OTHER", "GEN", "terminal:GEN-OTHER:GEN")
    channel = _channel(
        identifier="power-channel",
        value=-60_000.0,
        signal_type=MeasurementSignalType.POWER,
        phase=MeasurementPhase.THREE_PHASE,
        unit="W",
        source_id="power-meter-1",
        timestamp=10.0,
        sequence=1,
        terminal=terminal,
    )
    relay = ReversePowerRelay(
        _relay(), element_id="ansi32-2",
        relay_inputs={"active_power": RelayInput("active_power", channel)},
        settings=_ansi32_settings(),
    )

    decision = relay.evaluate(ProtectionContext(time=10.0))
    assert decision.valid is False
    assert decision.trip_request is False
    assert "not the configured generator" in decision.reason


def test_ansi24_vhz_pickup_and_delayed_decision() -> None:
    terminal = _Terminal("GEN-1", "GEN", "terminal:GEN-1:GEN")
    voltage = _channel(
        identifier="voltage-channel",
        value=12.1,
        signal_type=MeasurementSignalType.VOLTAGE,
        phase=MeasurementPhase.AB,
        unit="kV",
        source_id="pt-1",
        timestamp=10.0,
        sequence=1,
        terminal=terminal,
    )
    frequency = _channel(
        identifier="frequency-channel",
        value=50.0,
        signal_type=MeasurementSignalType.FREQUENCY,
        phase=MeasurementPhase.NONE,
        unit="Hz",
        source_id="frequency-estimator-1",
        timestamp=10.0,
        sequence=1,
        terminal=terminal,
    )
    relay = VoltsPerHertzRelay(
        _relay(), element_id="ansi24-1",
        relay_inputs={
            "voltage": RelayInput("voltage", voltage),
            "frequency": RelayInput("frequency", frequency),
        },
        settings=_ansi24_settings(),
    )

    first = relay.evaluate(ProtectionContext(time=10.0))
    assert first.valid is True
    assert first.pickup is True
    assert first.trip_request is False

    voltage.engineering_value = 12.1
    voltage.timestamp = 11.0
    voltage.sample_sequence = 2
    frequency.engineering_value = 50.0
    frequency.timestamp = 11.0
    frequency.sample_sequence = 2
    second = relay.evaluate(ProtectionContext(time=11.0))
    assert second.valid is True
    assert second.trip_request is True
    assert abs(second.metadata["volts_per_hertz_pu"] - 1.1) < 1e-12


def test_ansi24_rejects_incoherent_voltage_frequency_pair() -> None:
    terminal = _Terminal("GEN-1", "GEN", "terminal:GEN-1:GEN")
    voltage = _channel(
        identifier="voltage-channel",
        value=12.1,
        signal_type=MeasurementSignalType.VOLTAGE,
        phase=MeasurementPhase.AB,
        unit="kV",
        source_id="pt-1",
        timestamp=10.0,
        sequence=1,
        terminal=terminal,
    )
    frequency = _channel(
        identifier="frequency-channel",
        value=50.0,
        signal_type=MeasurementSignalType.FREQUENCY,
        phase=MeasurementPhase.NONE,
        unit="Hz",
        source_id="frequency-estimator-1",
        timestamp=10.01,
        sequence=1,
        terminal=terminal,
    )
    relay = VoltsPerHertzRelay(
        _relay(), element_id="ansi24-2",
        relay_inputs={
            "voltage": RelayInput("voltage", voltage),
            "frequency": RelayInput("frequency", frequency),
        },
        settings=_ansi24_settings(),
    )

    decision = relay.evaluate(ProtectionContext(time=10.01))
    assert decision.valid is False
    assert decision.trip_request is False
    assert "coherence skew" in decision.reason


def test_ansi24_pickup_must_exceed_rated_vhz() -> None:
    values = {
        "generator_id": "GEN-1",
        "terminal_id": "terminal:GEN-1:GEN",
        "terminal_role": "GEN",
        "voltage_instrument_id": "pt-1",
        "frequency_source_id": "frequency-estimator-1",
        "voltage_phase": "AB",
        "voltage_channel_polarity": 1,
        "rated_voltage_v": 11_000.0,
        "rated_frequency_hz": 50.0,
        "pickup_pu": 1.0,
        "dropout_pu": 0.98,
        "operating_delay_seconds": 1.0,
        "max_sample_gap_seconds": 1.5,
    }
    try:
        VoltsPerHertzSettings(**values)
    except ValueError as exc:
        assert "above the rated V/Hz base" in str(exc)
    else:
        raise AssertionError("ANSI 24 pickup at or below 1.0 pu must be rejected.")


def test_ansi24_and_ansi32_remain_partial_and_factory_blocked() -> None:
    for code, implementation in (("24", VoltsPerHertzRelay), ("32", ReversePowerRelay)):
        specification = get_protection_function(code)
        assert specification.status is ProtectionFunctionStatus.PARTIAL
        assert specification.implementation is implementation
        assert specification.input_contract is not None
        assert specification.settings_contract is None


def test_ansi32_latches_until_explicit_relay_reset() -> None:
    channel = _channel(
        identifier="power-channel",
        value=-60_000.0,
        signal_type=MeasurementSignalType.POWER,
        phase=MeasurementPhase.THREE_PHASE,
        unit="W",
        source_id="power-meter-1",
        timestamp=10.0,
        sequence=1,
    )
    relay = ReversePowerRelay(
        _relay(), element_id="ansi32-latch",
        relay_inputs={"active_power": RelayInput("active_power", channel)},
        settings=_ansi32_settings(),
    )
    relay.evaluate(ProtectionContext(time=10.0))
    channel.engineering_value = -60_000.0
    channel.timestamp = 11.0
    channel.sample_sequence = 2
    operated = relay.evaluate(ProtectionContext(time=11.0))
    assert operated.trip_request is True

    channel.available = False
    channel.timestamp = 12.0
    channel.sample_sequence = 3
    invalid_sample = relay.evaluate(ProtectionContext(time=12.0))
    assert invalid_sample.valid is False
    assert invalid_sample.trip_request is False

    channel.available = True
    channel.engineering_value = 100_000.0
    channel.timestamp = 13.0
    channel.sample_sequence = 4
    still_latched = relay.evaluate(ProtectionContext(time=13.0))
    assert still_latched.trip_request is True

    relay.reset()
    channel.timestamp = 14.0
    channel.sample_sequence = 5
    reset_decision = relay.evaluate(ProtectionContext(time=14.0))
    assert reset_decision.valid is True
    assert reset_decision.trip_request is False


def test_partial_generator_functions_cannot_be_composed_by_factory() -> None:
    for code in ("24", "32"):
        try:
            ProtectionFactory.create_element(
                relay=_relay(),
                element_id=f"partial-{code}",
                function_code=code,
                relay_inputs={},
                settings={},
            )
        except ValueError as exc:
            assert "not implemented" in str(exc)
        else:
            raise AssertionError(f"ANSI {code} must remain blocked until lifecycle closure.")
