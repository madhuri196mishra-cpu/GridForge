"""Application-side RTD and thermocouple acquisition and calibration.

This module deliberately contains no hardware or protocol driver. A plugin or
device adapter supplies a resistance / thermocouple-EMF sample, applies its
own authenticated producer envelope after conversion, and submits the
prepared engineering value through MeasurementChannelService.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Sequence

from core.measurement.measurement_channel import MeasurementQuality, MeasurementSignalType
from core.model.temperature_sensor import RTD, RTDWiringConfiguration, Thermocouple, ThermocoupleType


def _finite(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number.")
    return float(value)


def _coefficients(values: Sequence[float], field: str) -> tuple[float, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence) or not values:
        raise ValueError(f"{field} must be a non-empty coefficient sequence.")
    result = tuple(_finite(value, field) for value in values)
    if len(result) < 2:
        raise ValueError(f"{field} must contain at least two coefficients.")
    return result


def _polynomial(coefficients: tuple[float, ...], value: float) -> float:
    result = 0.0
    for coefficient in reversed(coefficients):
        result = result * value + coefficient
    if not math.isfinite(result):
        raise ValueError("Configured sensor polynomial produced a non-finite result.")
    return result


@dataclass(frozen=True, slots=True)
class TemperatureCalibration:
    """Versioned affine calibration applied after sensor linearization."""

    calibration_id: str
    revision: int
    gain: float = 1.0
    offset_c: float = 0.0
    valid_min_c: float = -273.15
    valid_max_c: float = 2000.0

    def __post_init__(self) -> None:
        if not isinstance(self.calibration_id, str) or not self.calibration_id.strip():
            raise ValueError("calibration_id must be a non-empty stable identity.")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise ValueError("calibration revision must be a positive integer.")
        if _finite(self.gain, "calibration gain") <= 0:
            raise ValueError("calibration gain must be positive.")
        _finite(self.offset_c, "calibration offset")
        lower = _finite(self.valid_min_c, "calibration valid_min_c")
        upper = _finite(self.valid_max_c, "calibration valid_max_c")
        if lower >= upper:
            raise ValueError("calibration valid_min_c must be lower than valid_max_c.")

    def apply(self, temperature_c: float) -> float:
        value = _finite(temperature_c, "linearized temperature")
        if value < self.valid_min_c or value > self.valid_max_c:
            raise ValueError("Temperature is outside the calibration's validated range.")
        calibrated = value * self.gain + self.offset_c
        if not math.isfinite(calibrated):
            raise ValueError("Calibration produced a non-finite temperature.")
        return calibrated


@dataclass(frozen=True, slots=True)
class RTDAcquisitionConfiguration:
    """Callendar–Van Dusen parameters for one RTD.

    lead_resistance_correction_ohm is the total lead resistance for 2-wire,
    the measured residual mismatch after 3-wire compensation for 3-wire, and
    exactly zero for 4-wire. It is never inferred from wiring configuration.
    """

    sensor_id: str
    wiring: RTDWiringConfiguration
    nominal_resistance_ohm: float
    coefficient_a: float
    coefficient_b: float
    coefficient_c: float = 0.0
    lead_resistance_correction_ohm: float | None = None
    minimum_temperature_c: float = -200.0
    maximum_temperature_c: float = 850.0
    calibration: TemperatureCalibration | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.sensor_id, str) or not self.sensor_id.strip():
            raise ValueError("RTD sensor_id must be a non-empty stable identity.")
        if not isinstance(self.wiring, RTDWiringConfiguration):
            raise TypeError("RTD wiring must be an RTDWiringConfiguration.")
        if _finite(self.nominal_resistance_ohm, "nominal resistance") <= 0:
            raise ValueError("RTD nominal resistance must be positive.")
        if _finite(self.coefficient_a, "coefficient_a") == 0:
            raise ValueError("RTD Callendar–Van Dusen coefficient_a cannot be zero.")
        for name in ("coefficient_a", "coefficient_b", "coefficient_c",
                     "minimum_temperature_c", "maximum_temperature_c"):
            _finite(getattr(self, name), name)
        if self.wiring in (RTDWiringConfiguration.TWO_WIRE, RTDWiringConfiguration.THREE_WIRE):
            if self.lead_resistance_correction_ohm is None:
                raise ValueError("Two-wire total lead resistance or three-wire residual lead mismatch must be explicitly configured.")
            _finite(self.lead_resistance_correction_ohm, "lead_resistance_correction_ohm")
        if self.minimum_temperature_c >= self.maximum_temperature_c:
            raise ValueError("RTD temperature limits are invalid.")
        if self.wiring is RTDWiringConfiguration.FOUR_WIRE and self.lead_resistance_correction_ohm not in (None, 0, 0.0):
            raise ValueError("Four-wire RTD acquisition must not apply a lead-resistance correction.")
        if self.wiring is RTDWiringConfiguration.TWO_WIRE and self.lead_resistance_correction_ohm < 0:
            raise ValueError("Two-wire lead resistance correction cannot be negative.")


@dataclass(frozen=True, slots=True)
class ThermocoupleAcquisitionConfiguration:
    """Type-specific polynomial linearization with explicit cold-junction compensation.

    Coefficients are in ascending-power order. The forward polynomial converts
    temperature in °C to reference EMF in mV; the inverse polynomial converts
    total compensated EMF in mV to temperature in °C. Coefficients must come
    from the declared thermocouple standard / calibrated instrument profile.
    """

    sensor_id: str
    thermocouple_type: ThermocoupleType
    emf_to_temperature_coefficients: tuple[float, ...]
    temperature_to_emf_coefficients: tuple[float, ...]
    calibration: TemperatureCalibration | None = None
    minimum_temperature_c: float = -200.0
    maximum_temperature_c: float = 1800.0

    def __post_init__(self) -> None:
        if not isinstance(self.sensor_id, str) or not self.sensor_id.strip():
            raise ValueError("Thermocouple sensor_id must be a non-empty stable identity.")
        if not isinstance(self.thermocouple_type, ThermocoupleType):
            raise TypeError("thermocouple_type must be a canonical ThermocoupleType.")
        object.__setattr__(self, "emf_to_temperature_coefficients",
                           _coefficients(self.emf_to_temperature_coefficients, "EMF-to-temperature coefficients"))
        object.__setattr__(self, "temperature_to_emf_coefficients",
                           _coefficients(self.temperature_to_emf_coefficients, "temperature-to-EMF coefficients"))
        if _finite(self.minimum_temperature_c, "minimum temperature") >= _finite(self.maximum_temperature_c, "maximum temperature"):
            raise ValueError("Thermocouple temperature limits are invalid.")


@dataclass(frozen=True, slots=True)
class PreparedTemperatureSample:
    channel_id: str
    sensor_id: str
    engineering_value_c: float
    quality: MeasurementQuality
    available: bool
    calibration_id: str | None
    calibration_revision: int | None
    raw_value: float
    raw_unit: str


class TemperatureAcquisitionService:
    """Linearize and calibrate physical temperature samples, then use trusted ingress."""

    def __init__(self, measurement_channel_service: Any) -> None:
        if not callable(getattr(measurement_channel_service, "publish_sample", None)):
            raise TypeError("measurement_channel_service must expose trusted publish_sample().")
        if not callable(getattr(measurement_channel_service, "require", None)):
            raise TypeError("measurement_channel_service must expose require().")
        self._channels = measurement_channel_service

    def prepare_registered_rtd(
        self, *, registry: Any, profile_id: str, sensor: RTD,
        resistance_ohm: float, quality: MeasurementQuality = MeasurementQuality.GOOD,
    ) -> PreparedTemperatureSample:
        """Prepare an RTD sample using the active project's validated profile."""
        profile = registry.require(profile_id)
        if profile.profile_kind != "RTD" or not isinstance(profile.configuration, RTDAcquisitionConfiguration):
            raise TypeError("Selected acquisition profile is not a typed RTD profile.")
        return self.prepare_rtd(
            channel_id=profile.channel_id, sensor=sensor,
            configuration=profile.configuration, resistance_ohm=resistance_ohm,
            quality=quality,
        )

    def prepare_registered_thermocouple(
        self, *, registry: Any, profile_id: str, sensor: Thermocouple,
        measured_emf_mv: float, cold_junction_temperature_c: float,
        quality: MeasurementQuality = MeasurementQuality.GOOD,
    ) -> PreparedTemperatureSample:
        """Prepare a thermocouple sample using the active project's validated profile."""
        profile = registry.require(profile_id)
        if profile.profile_kind != "THERMOCOUPLE" or not isinstance(profile.configuration, ThermocoupleAcquisitionConfiguration):
            raise TypeError("Selected acquisition profile is not a typed THERMOCOUPLE profile.")
        return self.prepare_thermocouple(
            channel_id=profile.channel_id, sensor=sensor,
            configuration=profile.configuration, measured_emf_mv=measured_emf_mv,
            cold_junction_temperature_c=cold_junction_temperature_c, quality=quality,
        )

    def prepare_rtd(
        self, *, channel_id: str, sensor: RTD, configuration: RTDAcquisitionConfiguration,
        resistance_ohm: float, quality: MeasurementQuality = MeasurementQuality.GOOD,
    ) -> PreparedTemperatureSample:
        if not isinstance(sensor, RTD) or not isinstance(configuration, RTDAcquisitionConfiguration):
            raise TypeError("RTD acquisition requires a Core RTD and RTDAcquisitionConfiguration.")
        if sensor.id != configuration.sensor_id or sensor.wiring_configuration is not configuration.wiring:
            raise ValueError("RTD acquisition configuration does not match the physical sensor identity/wiring.")
        resistance = _finite(resistance_ohm, "RTD resistance")
        if resistance <= 0:
            raise ValueError("RTD resistance must be positive.")
        if not sensor.in_service:
            raise ValueError("RTD is out of service and cannot provide an acquisition sample.")
        corrected = resistance - (configuration.lead_resistance_correction_ohm or 0.0)
        if corrected <= 0:
            raise ValueError("Lead compensation leaves a non-positive RTD element resistance.")
        temperature = self._rtd_temperature(corrected, configuration)
        return self._prepared(channel_id, sensor.id, temperature, resistance, "ohm", quality, configuration.calibration)

    @staticmethod
    def _rtd_temperature(resistance: float, config: RTDAcquisitionConfiguration) -> float:
        r0, a, b, c = (config.nominal_resistance_ohm, config.coefficient_a,
                       config.coefficient_b, config.coefficient_c)
        # Newton iteration on the configured Callendar–Van Dusen equation.
        temperature = (resistance / r0 - 1.0) / a if a else 0.0
        temperature = min(max(temperature, config.minimum_temperature_c), config.maximum_temperature_c)
        for _ in range(40):
            below_zero = temperature < 0.0
            factor = 1.0 + a * temperature + b * temperature * temperature
            derivative = a + 2.0 * b * temperature
            if below_zero:
                factor += c * (temperature - 100.0) * temperature ** 3
                derivative += c * (4.0 * temperature ** 3 - 300.0 * temperature ** 2)
            error = r0 * factor - resistance
            slope = r0 * derivative
            if not math.isfinite(error) or not math.isfinite(slope) or abs(slope) < 1e-15:
                raise ValueError("RTD Callendar–Van Dusen inversion is numerically singular.")
            step = error / slope
            temperature -= step
            if temperature < config.minimum_temperature_c - 1 or temperature > config.maximum_temperature_c + 1:
                raise ValueError("RTD resistance maps outside the configured temperature range.")
            if abs(step) < 1e-8:
                break
        else:
            raise ValueError("RTD Callendar–Van Dusen inversion did not converge.")
        if not config.minimum_temperature_c <= temperature <= config.maximum_temperature_c:
            raise ValueError("RTD temperature is outside the configured sensor range.")
        return temperature

    def prepare_thermocouple(
        self, *, channel_id: str, sensor: Thermocouple,
        configuration: ThermocoupleAcquisitionConfiguration, measured_emf_mv: float,
        cold_junction_temperature_c: float,
        quality: MeasurementQuality = MeasurementQuality.GOOD,
    ) -> PreparedTemperatureSample:
        if not isinstance(sensor, Thermocouple) or not isinstance(configuration, ThermocoupleAcquisitionConfiguration):
            raise TypeError("Thermocouple acquisition requires a Core Thermocouple and typed configuration.")
        if sensor.id != configuration.sensor_id or sensor.thermocouple_type is not configuration.thermocouple_type:
            raise ValueError("Thermocouple acquisition configuration does not match physical sensor identity/type.")
        if not sensor.in_service:
            raise ValueError("Thermocouple is out of service and cannot provide an acquisition sample.")
        measured = _finite(measured_emf_mv, "measured thermocouple EMF")
        cold_junction = _finite(cold_junction_temperature_c, "cold-junction temperature")
        if not configuration.minimum_temperature_c <= cold_junction <= configuration.maximum_temperature_c:
            raise ValueError("Cold-junction temperature is outside the configured thermocouple profile range.")
        reference_emf = _polynomial(configuration.temperature_to_emf_coefficients, cold_junction)
        hot_junction = _polynomial(configuration.emf_to_temperature_coefficients, measured + reference_emf)
        if not configuration.minimum_temperature_c <= hot_junction <= configuration.maximum_temperature_c:
            raise ValueError("Thermocouple temperature is outside the configured sensor range.")
        return self._prepared(channel_id, sensor.id, hot_junction, measured, "mV", quality, configuration.calibration)

    def _prepared(
        self, channel_id: str, sensor_id: str, temperature_c: float, raw_value: float,
        raw_unit: str, quality: MeasurementQuality, calibration: TemperatureCalibration | None,
    ) -> PreparedTemperatureSample:
        if not isinstance(quality, MeasurementQuality):
            raise TypeError("quality must be a MeasurementQuality.")
        if quality not in (MeasurementQuality.GOOD, MeasurementQuality.SUSPECT):
            raise ValueError("Only GOOD or SUSPECT acquired samples can be prepared; invalid/unavailable samples must not be converted to numbers.")
        channel = self._channels.require(channel_id)
        if channel.signal_type is not MeasurementSignalType.TEMPERATURE:
            raise ValueError("Acquisition target must be a TEMPERATURE MeasurementChannel.")
        if channel.unit not in ("degC", "°C", "C"):
            raise ValueError("RTD/thermocouple acquisition currently publishes Celsius channels only.")
        calibrated = calibration.apply(temperature_c) if calibration is not None else temperature_c
        return PreparedTemperatureSample(
            channel_id=channel.id, sensor_id=sensor_id, engineering_value_c=calibrated,
            quality=quality, available=True,
            calibration_id=calibration.calibration_id if calibration else None,
            calibration_revision=calibration.revision if calibration else None,
            raw_value=raw_value, raw_unit=raw_unit,
        )

    def publish(self, sample: PreparedTemperatureSample, *, attestation: Any) -> Any:
        """Publish the calibrated engineering value; signature verification remains authoritative."""
        if not isinstance(sample, PreparedTemperatureSample):
            raise TypeError("sample must be a PreparedTemperatureSample.")
        if getattr(attestation, "channel_id", None) != sample.channel_id:
            raise PermissionError("Attestation channel does not match the prepared sample.")
        if getattr(attestation, "quality", None) is not sample.quality or getattr(attestation, "available", None) is not sample.available:
            raise PermissionError("Attestation quality/availability does not match the prepared sample.")
        channel = self._channels.require(sample.channel_id)
        factor = getattr(channel, "scale", 1.0) * getattr(channel, "polarity", 1.0)
        if not math.isfinite(factor) or abs(factor) < 1e-15:
            raise ValueError("Target channel scale/polarity must have a finite non-zero product.")
        channel_input_value = sample.engineering_value_c / factor
        return self._channels.publish_sample(
            sample.channel_id, channel_input_value, attestation=attestation,
            quality=sample.quality, available=sample.available,
        )


__all__ = [
    "TemperatureCalibration", "RTDAcquisitionConfiguration",
    "ThermocoupleAcquisitionConfiguration", "PreparedTemperatureSample",
    "TemperatureAcquisitionService",
]
