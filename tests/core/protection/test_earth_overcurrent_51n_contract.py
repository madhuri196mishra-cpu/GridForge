# ============================================================
# File: tests/core/protection/test_earth_overcurrent_51n_contract.py
# GridForge V2 — ANSI 51N Earth Overcurrent Tests
# Author: Subhendu Mishra
# ============================================================

from types import SimpleNamespace

import pytest

from core.protection.residual_current import validate_ct_secondary_reference_basis

from core.measurement.measurement_channel import (
    MeasurementChannel,
    MeasurementQuality,
    MeasurementSignalType,
)
from core.model.relay import Relay
from core.protection.context import ProtectionContext
from core.protection.overcurrent import (
    EarthIECOvercurrentRelay,
    EarthIECOvercurrentSettings,
)
from core.protection.relay_input import RelayInput


def _relay(value: float, available: bool = True) -> EarthIECOvercurrentRelay:
    channel = MeasurementChannel(
        id="ICH-51N",
        signal_type=MeasurementSignalType.CURRENT,
        name="Residual current",
        unit="A",
        available=available,
        quality=MeasurementQuality.GOOD if available else MeasurementQuality.INVALID,
        raw_value=value,
    )
    relay = Relay(id="R1", relay_type="OVER_CURRENT", function_type="51N")
    relay_input = RelayInput("residual_current", channel)
    return EarthIECOvercurrentRelay(
        relay,
        element_id="OC51N",
        relay_inputs={"residual_current": relay_input},
        settings=EarthIECOvercurrentSettings(pickup=5.0, curve="SI", TMS=1.0),
    )


def test_51n_below_pickup_does_not_trip() -> None:
    decision = _relay(2.0).evaluate(ProtectionContext(time=1.0))
    assert decision.pickup is False
    assert decision.trip_request is False


def test_51n_pickup_starts_timed_operation() -> None:
    relay = _relay(10.0)
    decision = relay.evaluate(ProtectionContext(time=1.0))
    assert decision.pickup is True
    assert decision.operate is False
    assert decision.trip_request is False
    assert decision.operating_time is not None
    assert decision.operating_time > 0.0


def test_51n_operates_when_elapsed_time_reaches_characteristic() -> None:
    relay = _relay(10.0)
    first = relay.evaluate(ProtectionContext(time=1.0))
    assert first.operating_time is not None
    second = relay.evaluate(
        ProtectionContext(time=1.0 + first.operating_time)
    )
    assert second.pickup is True
    assert second.operate is True
    assert second.trip_request is True


def test_51n_pickup_resets_when_residual_current_falls_below_pickup() -> None:
    relay = _relay(10.0)
    relay.evaluate(ProtectionContext(time=1.0))
    relay.get_input("residual_current").channel.raw_value = 2.0
    reset_decision = relay.evaluate(ProtectionContext(time=2.0))
    assert reset_decision.pickup is False
    assert reset_decision.trip_request is False


def test_51n_missing_evaluation_time_is_invalid() -> None:
    decision = _relay(10.0).evaluate()
    assert decision.valid is False
    assert decision.trip_request is False


def test_51n_unusable_measurement_is_invalid() -> None:
    decision = _relay(10.0, available=False).evaluate(ProtectionContext(time=1.0))
    assert decision.valid is False
    assert decision.trip_request is False



def test_residual_source_reference_basis_matches_its_ct_channel_and_ratio() -> None:
    sample = SimpleNamespace(reference_basis_id="CT_SECONDARY_A:CT-A:CHANNEL-A:400")
    validate_ct_secondary_reference_basis(
        sample, instrument_id="CT-A", channel_id="CHANNEL-A", instrument_ratio=400.0
    )


@pytest.mark.parametrize(
    ("basis", "instrument_id", "channel_id", "ratio"),
    [
        ("CT_SECONDARY_A:CT-B:CHANNEL-A:400", "CT-A", "CHANNEL-A", 400.0),
        ("CT_SECONDARY_A:CT-A:CHANNEL-B:400", "CT-A", "CHANNEL-A", 400.0),
        ("CT_SECONDARY_A:CT-A:CHANNEL-A:200", "CT-A", "CHANNEL-A", 400.0),
        ("CT_SECONDARY_A:CT-A:CHANNEL-A:400", "CT-A", "CHANNEL-A", 200.0),
    ],
)
def test_residual_source_rejects_stale_or_cross_wired_reference_basis(
    basis: str, instrument_id: str, channel_id: str, ratio: float
) -> None:
    sample = SimpleNamespace(reference_basis_id=basis)
    with pytest.raises(ValueError, match="reference basis"):
        validate_ct_secondary_reference_basis(
            sample, instrument_id=instrument_id, channel_id=channel_id, instrument_ratio=ratio
        )
