from types import SimpleNamespace

import pytest

from core.application.services.temperature_acquisition_service import (
    RTDAcquisitionConfiguration,
    TemperatureAcquisitionService,
    TemperatureCalibration,
    ThermocoupleAcquisitionConfiguration,
)
from core.measurement.measurement_channel import MeasurementQuality, MeasurementSignalType
from core.model.temperature_sensor import (
    RTD, RTDWiringConfiguration, Thermocouple, ThermocoupleType,
)


class _ChannelService:
    def __init__(self):
        self.channel = SimpleNamespace(
            id="TEMP-CH-1", signal_type=MeasurementSignalType.TEMPERATURE, unit="degC",
            scale=2.0, polarity=-1.0,
        )
        self.published = None

    def require(self, channel_id):
        assert channel_id == self.channel.id
        return self.channel

    def publish_sample(self, channel_id, value, **kwargs):
        self.published = (channel_id, value, kwargs)
        return "published"


def test_rtd_callendar_van_dusen_and_calibration_prepare_celsius_sample():
    channels = _ChannelService()
    service = TemperatureAcquisitionService(channels)
    sensor = RTD("RTD-1", wiring_configuration=RTDWiringConfiguration.THREE_WIRE)
    config = RTDAcquisitionConfiguration(
        sensor_id="RTD-1", wiring=RTDWiringConfiguration.THREE_WIRE,
        nominal_resistance_ohm=100.0, coefficient_a=0.0039083,
        coefficient_b=-5.775e-7, lead_resistance_correction_ohm=0.02,
        calibration=TemperatureCalibration("CAL-1", 2, offset_c=0.5),
    )

    sample = service.prepare_rtd(
        channel_id="TEMP-CH-1", sensor=sensor, configuration=config,
        resistance_ohm=138.5255, quality=MeasurementQuality.SUSPECT,
    )

    assert sample.engineering_value_c == pytest.approx(100.5, abs=0.1)
    assert sample.quality is MeasurementQuality.SUSPECT
    assert sample.calibration_id == "CAL-1"
    assert sample.raw_unit == "ohm"


def test_rtd_rejects_configuration_for_different_sensor_or_wiring():
    channels = _ChannelService()
    service = TemperatureAcquisitionService(channels)
    sensor = RTD("RTD-1", wiring_configuration=RTDWiringConfiguration.TWO_WIRE)
    config = RTDAcquisitionConfiguration(
        sensor_id="RTD-2", wiring=RTDWiringConfiguration.TWO_WIRE,
        nominal_resistance_ohm=100.0, coefficient_a=0.0039083,
        coefficient_b=-5.775e-7, lead_resistance_correction_ohm=0.0,
    )
    with pytest.raises(ValueError, match="physical sensor"):
        service.prepare_rtd(
            channel_id="TEMP-CH-1", sensor=sensor, configuration=config,
            resistance_ohm=100.0,
        )


def test_thermocouple_applies_cold_junction_compensation_and_calibration():
    channels = _ChannelService()
    service = TemperatureAcquisitionService(channels)
    sensor = Thermocouple("TC-1", thermocouple_type=ThermocoupleType.K)
    config = ThermocoupleAcquisitionConfiguration(
        sensor_id="TC-1", thermocouple_type=ThermocoupleType.K,
        emf_to_temperature_coefficients=(0.0, 100.0),
        temperature_to_emf_coefficients=(0.0, 0.01),
        calibration=TemperatureCalibration("TC-CAL-1", 1, offset_c=2.0),
        minimum_temperature_c=-100.0, maximum_temperature_c=500.0,
    )

    sample = service.prepare_thermocouple(
        channel_id="TEMP-CH-1", sensor=sensor, configuration=config,
        measured_emf_mv=1.0, cold_junction_temperature_c=25.0,
    )

    assert sample.engineering_value_c == pytest.approx(127.0)
    assert sample.raw_unit == "mV"
    assert sample.calibration_revision == 1


def test_invalid_quality_is_not_converted_to_a_numeric_sample():
    channels = _ChannelService()
    service = TemperatureAcquisitionService(channels)
    sensor = RTD("RTD-1", wiring_configuration=RTDWiringConfiguration.TWO_WIRE)
    config = RTDAcquisitionConfiguration(
        sensor_id="RTD-1", wiring=RTDWiringConfiguration.TWO_WIRE,
        nominal_resistance_ohm=100.0, coefficient_a=0.0039083,
        coefficient_b=-5.775e-7, lead_resistance_correction_ohm=0.0,
    )
    with pytest.raises(ValueError, match="GOOD or SUSPECT"):
        service.prepare_rtd(
            channel_id="TEMP-CH-1", sensor=sensor, configuration=config,
            resistance_ohm=100.0, quality=MeasurementQuality.INVALID,
        )


def test_publish_requires_matching_attestation_and_uses_trusted_channel_ingress():
    channels = _ChannelService()
    service = TemperatureAcquisitionService(channels)
    sensor = RTD("RTD-1", wiring_configuration=RTDWiringConfiguration.TWO_WIRE)
    config = RTDAcquisitionConfiguration(
        sensor_id="RTD-1", wiring=RTDWiringConfiguration.TWO_WIRE,
        nominal_resistance_ohm=100.0, coefficient_a=0.0039083,
        coefficient_b=-5.775e-7, lead_resistance_correction_ohm=0.0,
        calibration=TemperatureCalibration("PUB-CAL", 1, offset_c=10.0),
    )
    sample = service.prepare_rtd(
        channel_id="TEMP-CH-1", sensor=sensor, configuration=config,
        resistance_ohm=100.0,
    )
    attestation = SimpleNamespace(
        channel_id="TEMP-CH-1", quality=MeasurementQuality.GOOD, available=True,
    )

    assert service.publish(sample, attestation=attestation) == "published"
    assert channels.published[0] == "TEMP-CH-1"
    assert channels.published[1] == pytest.approx(-5.0, abs=1e-6)
    assert channels.published[2]["attestation"] is attestation


def test_publish_rejects_attestation_for_another_channel():
    channels = _ChannelService()
    service = TemperatureAcquisitionService(channels)
    sensor = RTD("RTD-1", wiring_configuration=RTDWiringConfiguration.TWO_WIRE)
    config = RTDAcquisitionConfiguration(
        sensor_id="RTD-1", wiring=RTDWiringConfiguration.TWO_WIRE,
        nominal_resistance_ohm=100.0, coefficient_a=0.0039083,
        coefficient_b=-5.775e-7, lead_resistance_correction_ohm=0.0,
    )
    sample = service.prepare_rtd(
        channel_id="TEMP-CH-1", sensor=sensor, configuration=config,
        resistance_ohm=100.0,
    )
    attestation = SimpleNamespace(
        channel_id="OTHER", quality=MeasurementQuality.GOOD, available=True,
    )
    with pytest.raises(PermissionError, match="channel"):
        service.publish(sample, attestation=attestation)
