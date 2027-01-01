"""Immutable provider contracts for device-specific TCC characteristics.

Provider implementations belong to validated plugins, not Core. Core owns
validated data contracts only; no device physics, coefficients or curve data.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Protocol, runtime_checkable
from urllib.parse import urlparse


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
class TCCSourceEvidence:
    evidence_id: str
    manufacturer: str
    equipment_model: str
    document_title: str
    document_revision: str
    page_reference: str
    curve_reference: str
    source_uri: str | None = None

    def __post_init__(self) -> None:
        for name in ("evidence_id", "manufacturer", "equipment_model", "document_title",
                     "document_revision", "page_reference", "curve_reference"):
            object.__setattr__(self, name, _required_text(getattr(self, name), name))
        if self.source_uri is not None:
            uri = _required_text(self.source_uri, "source_uri")
            parsed = urlparse(uri)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("source_uri must be an absolute HTTP(S) URI.")
            object.__setattr__(self, "source_uri", uri)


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
class TCCCharacteristicRequest:
    device_id: str
    project_id: str
    configuration_revision: str
    device_family: TCCDeviceFamily
    inputs: tuple[TCCScalarInput, ...]
    manufacturer: str | None = None
    equipment_model: str | None = None
    characteristic_id: str | None = None
    catalogue_revision: str | None = None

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
        if len({item.name.casefold() for item in values}) != len(values):
            raise ValueError("provider input names must be unique.")
        object.__setattr__(self, "inputs", values)
        optional = ("manufacturer", "equipment_model", "characteristic_id", "catalogue_revision")
        for field in optional:
            value = getattr(self, field)
            if value is not None:
                object.__setattr__(self, field, _required_text(value, field))
        supplied = [getattr(self, field) is not None for field in optional]
        if any(supplied) and not all(supplied):
            raise ValueError("Manufacturer, model, characteristic and catalogue revision must be supplied together.")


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
        for field, expected in (("points", TCCCharacteristicPoint),
                                ("operating_band", TCCOperatingBand),
                                ("source_evidence", TCCSourceEvidence)):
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
        ids = tuple(_required_text(item, "source_evidence_id") for item in self.source_evidence_ids)
        detailed = tuple(item.evidence_id for item in self.source_evidence)
        if len(set(ids)) != len(ids) or len(set(detailed)) != len(detailed):
            raise ValueError("source evidence identifiers must be unique.")
        if detailed and ids and set(detailed) != set(ids):
            raise ValueError("detailed source evidence must match source_evidence_ids.")
        if detailed and not ids:
            ids = detailed
        object.__setattr__(self, "source_evidence_ids", ids)


@runtime_checkable
class TCCCharacteristicProvider(Protocol):
    @property
    def provider_id(self) -> str: ...

    @property
    def provider_version(self) -> str: ...

    @property
    def supported_families(self) -> frozenset[TCCDeviceFamily]: ...

    def calculate(self, request: TCCCharacteristicRequest) -> TCCCharacteristicResult: ...


__all__ = [
    "TCCDeviceFamily", "TCCSourceEvidence", "TCCScalarInput",
    "TCCCharacteristicRequest", "TCCCharacteristicPoint", "TCCOperatingBand",
    "TCCCharacteristicResult", "TCCCharacteristicProvider",
]
