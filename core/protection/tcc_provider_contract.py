"""Immutable provider contracts for device-specific TCC characteristics.

Provider implementations belong to validated plugins, not Core. This module
defines data contracts only; it owns no coefficients, equations, registry,
persistence, device identity registry, or presentation behavior.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Protocol, runtime_checkable
from urllib.parse import urlsplit


class TCCDeviceFamily(str, Enum):
    FUSE = "fuse"
    BREAKER = "breaker"
    TRIP_UNIT = "trip_unit"
    OVERCURRENT_RELAY = "overcurrent_relay"
    RECLOSER = "recloser"
    MOTOR_PROTECTION = "motor_protection"
    TRANSFORMER_PROTECTION = "transformer_protection"


def _positive(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be numeric, not bool.")
    result = float(value)
    if not isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and positive.")
    return result


def _required_text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


@dataclass(frozen=True, slots=True)
class TCCScalarInput:
    name: str
    value: float
    unit: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _required_text(self.name, "name"))
        object.__setattr__(self, "unit", _required_text(self.unit, "unit"))
        object.__setattr__(self, "value", _positive(self.value, "value"))


@dataclass(frozen=True, slots=True)
class TCCTextInput:
    """Named textual setting passed without lossy numeric encoding."""

    name: str
    value: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _required_text(self.name, "name"))
        object.__setattr__(self, "value", _required_text(self.value, "value"))


@dataclass(frozen=True, slots=True)
class TCCCharacteristicRequest:
    device_id: str
    project_id: str
    configuration_revision: str
    device_family: TCCDeviceFamily
    inputs: tuple[TCCScalarInput, ...]
    attributes: tuple[TCCTextInput, ...] = ()

    def __post_init__(self) -> None:
        for field in ("device_id", "project_id", "configuration_revision"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        if not isinstance(self.device_family, TCCDeviceFamily):
            raise TypeError("device_family must be a TCCDeviceFamily.")
        if not isinstance(self.inputs, (tuple, list)):
            raise TypeError("inputs must be a tuple or list.")
        values = tuple(self.inputs)
        if any(not isinstance(item, TCCScalarInput) for item in values):
            raise TypeError("inputs must contain TCCScalarInput values.")
        names = [item.name.casefold() for item in values]
        if len(names) != len(set(names)):
            raise ValueError("provider input names must be unique.")
        object.__setattr__(self, "inputs", values)
        if not isinstance(self.attributes, (tuple, list)):
            raise TypeError("attributes must be a tuple or list.")
        attributes = tuple(self.attributes)
        if any(not isinstance(item, TCCTextInput) for item in attributes):
            raise TypeError("attributes must contain TCCTextInput values.")
        attribute_names = [item.name.casefold() for item in attributes]
        if len(attribute_names) != len(set(attribute_names)):
            raise ValueError("provider attribute names must be unique.")
        object.__setattr__(self, "attributes", attributes)


@dataclass(frozen=True, slots=True)
class TCCCharacteristicPoint:
    current_a: float
    operating_time_s: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "current_a", _positive(self.current_a, "current_a"))
        object.__setattr__(self, "operating_time_s", _positive(self.operating_time_s, "operating_time_s"))


@dataclass(frozen=True, slots=True)
class TCCOperatingBand:
    current_a: float
    minimum_time_s: float
    maximum_time_s: float

    def __post_init__(self) -> None:
        for field in ("current_a", "minimum_time_s", "maximum_time_s"):
            object.__setattr__(self, field, _positive(getattr(self, field), field))
        if self.minimum_time_s > self.maximum_time_s:
            raise ValueError("minimum_time_s cannot exceed maximum_time_s.")


@dataclass(frozen=True, slots=True)
class TCCSourceEvidence:
    """Traceable source record supporting a provider characteristic.

    References identify the exact manufacturer/standard publication location.
    The contract stores citations only; it does not claim that a source is
    authentic or that a curve has been independently commissioned.
    """

    evidence_id: str
    manufacturer: str
    equipment_model: str
    document_title: str
    document_revision: str
    page_reference: str
    curve_reference: str
    source_uri: str | None = None

    def __post_init__(self) -> None:
        for field in (
            "evidence_id", "manufacturer", "equipment_model", "document_title",
            "document_revision", "page_reference", "curve_reference",
        ):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        if self.source_uri is not None:
            value = _required_text(self.source_uri, "source_uri")
            parsed = urlsplit(value)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
                raise ValueError("source_uri must be an absolute HTTP(S) URI when supplied.")
            if parsed.username is not None or parsed.password is not None:
                raise ValueError("source_uri must not embed credentials.")
            object.__setattr__(self, "source_uri", value)


@dataclass(frozen=True, slots=True)
class TCCCharacteristicResult:
    provider_id: str
    provider_version: str
    standard: str
    characteristic_id: str
    points: tuple[TCCCharacteristicPoint, ...]
    operating_band: tuple[TCCOperatingBand, ...] = ()
    source_evidence_ids: tuple[str, ...] = ()
    source_evidence: tuple[TCCSourceEvidence, ...] = ()

    def __post_init__(self) -> None:
        for field in ("provider_id", "provider_version", "standard", "characteristic_id"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        for field, expected in (("points", TCCCharacteristicPoint), ("operating_band", TCCOperatingBand)):
            value = getattr(self, field)
            if not isinstance(value, (tuple, list)):
                raise TypeError(f"{field} must be a tuple or list.")
            detached = tuple(value)
            if any(not isinstance(item, expected) for item in detached):
                raise TypeError(f"{field} contains an unsupported value.")
            object.__setattr__(self, field, detached)
        if len(self.points) < 2:
            raise ValueError("a characteristic requires at least two points.")
        if any(b.current_a <= a.current_a for a, b in zip(self.points, self.points[1:])):
            raise ValueError("characteristic current samples must strictly increase.")
        if self.operating_band and len(self.operating_band) != len(self.points):
            raise ValueError("operating band must align one-to-one with curve points.")
        if self.operating_band and any(
            band.current_a != point.current_a for point, band in zip(self.points, self.operating_band)
        ):
            raise ValueError("operating-band currents must match curve-point currents.")
        if not isinstance(self.source_evidence_ids, (tuple, list)):
            raise TypeError("source_evidence_ids must be a tuple or list.")
        evidence_ids = tuple(self.source_evidence_ids)
        if any(not isinstance(item, str) or not item.strip() for item in evidence_ids):
            raise ValueError("source evidence identifiers must be non-empty strings.")
        evidence_ids = tuple(item.strip() for item in evidence_ids)
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("source evidence identifiers must be unique.")
        if not isinstance(self.source_evidence, (tuple, list)):
            raise TypeError("source_evidence must be a tuple or list.")
        evidence_records = tuple(self.source_evidence)
        if any(not isinstance(item, TCCSourceEvidence) for item in evidence_records):
            raise TypeError("source_evidence must contain TCCSourceEvidence values.")
        record_ids = tuple(item.evidence_id for item in evidence_records)
        if len(record_ids) != len(set(record_ids)):
            raise ValueError("source evidence records must have unique identities.")
        if evidence_records and evidence_ids and not set(record_ids).issubset(set(evidence_ids)):
            raise ValueError("detailed source evidence must be declared in source_evidence_ids.")
        if evidence_records and not evidence_ids:
            evidence_ids = record_ids
        object.__setattr__(self, "source_evidence_ids", evidence_ids)
        object.__setattr__(self, "source_evidence", evidence_records)


@runtime_checkable
class TCCCharacteristicProvider(Protocol):
    @property
    def provider_id(self) -> str: ...

    @property
    def provider_version(self) -> str: ...

    @property
    def supported_families(self) -> frozenset[TCCDeviceFamily]: ...

    def calculate(self, request: TCCCharacteristicRequest) -> TCCCharacteristicResult:
        """Return a validated characteristic or raise an actionable diagnostic."""


__all__ = [
    "TCCDeviceFamily", "TCCScalarInput", "TCCTextInput", "TCCCharacteristicRequest",
    "TCCCharacteristicPoint", "TCCOperatingBand", "TCCSourceEvidence", "TCCCharacteristicResult",
    "TCCCharacteristicProvider",
]
