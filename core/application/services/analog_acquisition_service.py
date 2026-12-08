"""Application adapters for configured industrial analog inputs.

No hardware driver is implemented here. A device/protocol adapter supplies
an authenticated raw reading and MeasurementSampleAttestation; this service
performs range validation, linear scaling and calibration before using the
project's trusted MeasurementChannelService ingress.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Any

from core.measurement.measurement_channel import MeasurementQuality, MeasurementSignalType


class AnalogInputKind(Enum):
    CURRENT_4_20_MA = "4-20mA"
    VOLTAGE = "VOLTAGE"


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number.")
    return float(value)


@dataclass(frozen=True, slots=True)
class AnalogCalibration:
    calibration_id: str
    revision: int
    gain: float = 1.0
    offset: float = 0.0
    valid_min: float = -1.0e12
    valid_max: float = 1.0e12

    def __post_init__(self) -> None:
        if not isinstance(self.calibration_id, str) or not self.calibration_id.strip():
            raise ValueError("calibration_id must be a non-empty stable identity.")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise ValueError("calibration revision must be a positive integer.")
        if _number(self.gain, "calibration gain") <= 0:
            raise ValueError("calibration gain must be positive.")
        _number(self.offset, "calibration offset")
        if _number(self.valid_min, "calibration valid_min") >= _number(self.valid_max, "calibration valid_max"):
            raise ValueError("calibration valid_min must be lower than valid_max.")

    def apply(self, value: float) -> float:
        value = _number(value, "uncalibrated engineering value")
        if not self.valid_min <= value <= self.valid_max:
            raise ValueError("Engineering value is outside the calibration's validated range.")
        result = value * self.gain + self.offset
        if not math.isfinite(result):
            raise ValueError("Analog calibration produced a non-finite result.")
        return result


@dataclass(frozen=True, slots=True)
class AnalogInputConfiguration:
    input_id: str
    kind: AnalogInputKind
    signal_type: MeasurementSignalType
    raw_unit: str
    engineering_unit: str
    raw_min: float
    raw_max: float
    engineering_min: float
    engineering_max: float
    calibration: AnalogCalibration | None = None
    overrange_tolerance: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.input_id, str) or not self.input_id.strip():
            raise ValueError("input_id must be a non-empty stable identity.")
        if not isinstance(self.kind, AnalogInputKind):
            raise TypeError("kind must be an AnalogInputKind.")
        if not isinstance(self.signal_type, MeasurementSignalType):
            raise TypeError("signal_type must be a MeasurementSignalType.")
        if self.signal_type is MeasurementSignalType.DIGITAL:
            raise ValueError("Analog input cannot target a DIGITAL MeasurementChannel.")
        if self.calibration is not None and not isinstance(self.calibration, AnalogCalibration):
            raise TypeError("calibration must be an AnalogCalibration when provided.")
        if not isinstance(self.raw_unit, str) or not self.raw_unit.strip():
            raise ValueError("raw_unit must be explicit.")
        if not isinstance(self.engineering_unit, str) or not self.engineering_unit.strip():
            raise ValueError("engineering_unit must be explicit.")
        raw_min = _number(self.raw_min, "raw_min")
        raw_max = _number(self.raw_max, "raw_max")
        eng_min = _number(self.engineering_min, "engineering_min")
        eng_max = _number(self.engineering_max, "engineering_max")
        if raw_min >= raw_max or eng_min >= eng_max:
            raise ValueError("Analog input and engineering ranges must be increasing.")
        if _number(self.overrange_tolerance, "overrange_tolerance") < 0:
            raise ValueError("overrange_tolerance cannot be negative.")
        if self.kind is AnalogInputKind.CURRENT_4_20_MA and (self.raw_unit != "mA" or raw_min != 4.0 or raw_max != 20.0):
            raise ValueError("4–20 mA input must use raw_unit='mA' and an exact 4.0–20.0 mA nominal range.")
        if self.kind is AnalogInputKind.VOLTAGE and self.raw_unit != "V":
            raise ValueError("Voltage input must use raw_unit='V'.")


@dataclass(frozen=True, slots=True)
class PreparedAnalogSample:
    channel_id: str
    input_id: str
    raw_value: float
    raw_unit: str
    engineering_value: float
    engineering_unit: str
    quality: MeasurementQuality
    calibration_id: str | None
    calibration_revision: int | None


class AnalogAcquisitionService:
    """Linearize current/voltage inputs and publish through trusted channel ingress."""

    def __init__(self, measurement_channel_service: Any) -> None:
        if not callable(getattr(measurement_channel_service, "require", None)) or not callable(getattr(measurement_channel_service, "publish_sample", None)):
            raise TypeError("measurement_channel_service must expose require() and publish_sample().")
        self._channels = measurement_channel_service

    def prepare_registered(
        self, *, registry: Any, profile_id: str, raw_value: float,
        quality: MeasurementQuality = MeasurementQuality.GOOD,
    ) -> PreparedAnalogSample:
        """Prepare using the active project's validated typed profile."""
        profile = registry.require(profile_id)
        if profile.profile_kind != "ANALOG" or not isinstance(profile.configuration, AnalogInputConfiguration):
            raise TypeError("Selected acquisition profile is not a typed ANALOG profile.")
        return self.prepare(
            channel_id=profile.channel_id, configuration=profile.configuration,
            raw_value=raw_value, quality=quality,
        )

    def prepare(
        self, *, channel_id: str, configuration: AnalogInputConfiguration,
        raw_value: float, quality: MeasurementQuality = MeasurementQuality.GOOD,
    ) -> PreparedAnalogSample:
        if not isinstance(configuration, AnalogInputConfiguration):
            raise TypeError("configuration must be an AnalogInputConfiguration.")
        if not isinstance(quality, MeasurementQuality):
            raise TypeError("quality must be a MeasurementQuality.")
        if quality not in (MeasurementQuality.GOOD, MeasurementQuality.SUSPECT):
            raise ValueError("Only GOOD or SUSPECT analog samples can be converted.")
        raw = _number(raw_value, "analog raw value")
        tolerance = configuration.overrange_tolerance
        if raw < configuration.raw_min - tolerance or raw > configuration.raw_max + tolerance:
            raise ValueError("Analog input is outside the configured electrical input range.")
        # Clamp only within the explicitly configured overrange tolerance.
        bounded = min(max(raw, configuration.raw_min), configuration.raw_max)
        fraction = (bounded - configuration.raw_min) / (configuration.raw_max - configuration.raw_min)
        engineering = configuration.engineering_min + fraction * (configuration.engineering_max - configuration.engineering_min)
        if configuration.calibration is not None:
            engineering = configuration.calibration.apply(engineering)
        channel = self._channels.require(channel_id)
        if channel.signal_type is not configuration.signal_type:
            raise ValueError("Analog input signal type does not match the target MeasurementChannel.")
        if channel.unit != configuration.engineering_unit:
            raise ValueError("Analog input engineering unit does not match the target MeasurementChannel.")
        if not math.isfinite(engineering):
            raise ValueError("Analog input conversion produced a non-finite engineering value.")
        return PreparedAnalogSample(
            channel_id=channel.id, input_id=configuration.input_id,
            raw_value=raw, raw_unit=configuration.raw_unit,
            engineering_value=engineering, engineering_unit=configuration.engineering_unit,
            quality=quality,
            calibration_id=configuration.calibration.calibration_id if configuration.calibration else None,
            calibration_revision=configuration.calibration.revision if configuration.calibration else None,
        )

    def publish(self, sample: PreparedAnalogSample, *, attestation: Any) -> Any:
        if not isinstance(sample, PreparedAnalogSample):
            raise TypeError("sample must be a PreparedAnalogSample.")
        if getattr(attestation, "channel_id", None) != sample.channel_id:
            raise PermissionError("Attestation channel does not match the prepared analog sample.")
        if getattr(attestation, "quality", None) is not sample.quality or getattr(attestation, "available", None) is not True:
            raise PermissionError("Attestation quality/availability does not match the prepared analog sample.")
        channel = self._channels.require(sample.channel_id)
        factor = channel.scale * channel.polarity
        if not math.isfinite(factor) or abs(factor) < 1e-15:
            raise ValueError("Target channel scale/polarity must have a finite non-zero product.")
        # MeasurementChannel applies scale and polarity after storing the
        # published value. Invert that transform so consumers receive the
        # calibrated engineering value exactly once.
        channel_input_value = sample.engineering_value / factor
        return self._channels.publish_sample(
            sample.channel_id, channel_input_value, attestation=attestation,
            quality=sample.quality, available=True,
        )


__all__ = [
    "AnalogInputKind", "AnalogCalibration", "AnalogInputConfiguration",
    "PreparedAnalogSample", "AnalogAcquisitionService",
]
