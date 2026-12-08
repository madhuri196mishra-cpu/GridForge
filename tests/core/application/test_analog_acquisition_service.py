from types import SimpleNamespace

import pytest

from core.application.services.analog_acquisition_service import (
    AnalogAcquisitionService, AnalogCalibration, AnalogInputConfiguration,
    AnalogInputKind,
)
from core.measurement.measurement_channel import MeasurementQuality, MeasurementSignalType


class _Channels:
    def __init__(self, *, unit="bar", signal_type=MeasurementSignalType.CUSTOM, scale=1.0, polarity=1.0):
        self.channel = SimpleNamespace(
            id="AI-CH-1", unit=unit, signal_type=signal_type,
            scale=scale, polarity=polarity,
        )
        self.published = None

    def require(self, channel_id):
        assert channel_id == self.channel.id
        return self.channel

    def publish_sample(self, channel_id, value, **kwargs):
        self.published = (channel_id, value, kwargs)
        return "published"


def _config(**overrides):
    values = dict(
        input_id="AI-101", kind=AnalogInputKind.CURRENT_4_20_MA,
        signal_type=MeasurementSignalType.CUSTOM, raw_unit="mA",
        engineering_unit="bar", raw_min=4.0, raw_max=20.0,
        engineering_min=0.0, engineering_max=10.0,
    )
    values.update(overrides)
    return AnalogInputConfiguration(**values)


def test_4_20_ma_maps_to_engineering_range_and_applies_calibration():
    channels = _Channels()
    service = AnalogAcquisitionService(channels)
    config = _config(calibration=AnalogCalibration("CAL-AI-1", 1, gain=1.01, offset=0.1))

    sample = service.prepare(
        channel_id="AI-CH-1", configuration=config, raw_value=12.0,
    )

    assert sample.engineering_value == pytest.approx(5.15)
    assert sample.raw_value == 12.0
    assert sample.raw_unit == "mA"
    assert sample.calibration_revision == 1


def test_voltage_input_maps_configured_range():
    channels = _Channels(unit="degC", signal_type=MeasurementSignalType.TEMPERATURE)
    service = AnalogAcquisitionService(channels)
    config = _config(
        kind=AnalogInputKind.VOLTAGE, raw_unit="V", raw_min=1.0, raw_max=5.0,
        engineering_unit="degC", signal_type=MeasurementSignalType.TEMPERATURE,
        engineering_min=-50.0, engineering_max=150.0,
    )

    sample = service.prepare(channel_id="AI-CH-1", configuration=config, raw_value=3.0)

    assert sample.engineering_value == pytest.approx(50.0)


def test_input_rejects_electrical_overrange_and_invalid_quality():
    service = AnalogAcquisitionService(_Channels())
    config = _config()
    with pytest.raises(ValueError, match="electrical input range"):
        service.prepare(channel_id="AI-CH-1", configuration=config, raw_value=21.0)
    with pytest.raises(ValueError, match="GOOD or SUSPECT"):
        service.prepare(
            channel_id="AI-CH-1", configuration=config, raw_value=12.0,
            quality=MeasurementQuality.INVALID,
        )


def test_input_rejects_channel_type_or_unit_mismatch():
    service = AnalogAcquisitionService(_Channels(unit="kPa"))
    with pytest.raises(ValueError, match="unit"):
        service.prepare(channel_id="AI-CH-1", configuration=_config(), raw_value=12.0)


def test_publish_compensates_channel_scale_and_polarity_before_trusted_ingress():
    channels = _Channels(scale=2.0, polarity=-1.0)
    service = AnalogAcquisitionService(channels)
    sample = service.prepare(
        channel_id="AI-CH-1", configuration=_config(), raw_value=12.0,
    )
    attestation = SimpleNamespace(
        channel_id="AI-CH-1", quality=MeasurementQuality.GOOD, available=True,
    )

    assert service.publish(sample, attestation=attestation) == "published"
    assert channels.published[1] == pytest.approx(-2.5)
    assert channels.published[2]["attestation"] is attestation


def test_publish_rejects_mismatched_attestation():
    service = AnalogAcquisitionService(_Channels())
    sample = service.prepare(channel_id="AI-CH-1", configuration=_config(), raw_value=12.0)
    attestation = SimpleNamespace(
        channel_id="OTHER", quality=MeasurementQuality.GOOD, available=True,
    )
    with pytest.raises(PermissionError, match="channel"):
        service.publish(sample, attestation=attestation)
