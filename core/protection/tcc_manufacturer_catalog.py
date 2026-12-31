"""Evidence-backed manufacturer TCC catalogue records.

This module contains immutable catalogue metadata and validation only. It
contains no manufacturer curves, inferred ratings, interpolation, or trip
physics. Curve samples must be transcribed/verified by a plugin from its
identified source publication before a profile can be constructed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .tcc_provider_contract import (
    TCCCharacteristicPoint,
    TCCCharacteristicResult,
    TCCDeviceFamily,
    TCCOperatingBand,
    TCCSourceEvidence,
)


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


@dataclass(frozen=True, slots=True)
class TCCManufacturerCurveProfile:
    """One manufacturer/model/family curve with complete source and tolerance data."""

    manufacturer: str
    equipment_model: str
    device_family: TCCDeviceFamily
    catalogue_revision: str
    characteristic_id: str
    standard: str
    points: tuple[TCCCharacteristicPoint, ...]
    operating_band: tuple[TCCOperatingBand, ...]
    source_evidence: tuple[TCCSourceEvidence, ...]

    def __post_init__(self) -> None:
        for field in (
            "manufacturer", "equipment_model", "catalogue_revision",
            "characteristic_id", "standard",
        ):
            object.__setattr__(self, field, _text(getattr(self, field), field))
        if not isinstance(self.device_family, TCCDeviceFamily):
            raise TypeError("device_family must be a TCCDeviceFamily.")
        for field, expected in (
            ("points", TCCCharacteristicPoint),
            ("operating_band", TCCOperatingBand),
            ("source_evidence", TCCSourceEvidence),
        ):
            values = getattr(self, field)
            if not isinstance(values, (tuple, list)):
                raise TypeError(f"{field} must be a tuple or list.")
            detached = tuple(values)
            if any(not isinstance(item, expected) for item in detached):
                raise TypeError(f"{field} contains an unsupported value.")
            object.__setattr__(self, field, detached)
        if len(self.points) < 2:
            raise ValueError("manufacturer profile requires at least two curve points.")
        if len(self.operating_band) != len(self.points):
            raise ValueError("manufacturer tolerance band must align with every curve point.")
        if any(b.current_a <= a.current_a for a, b in zip(self.points, self.points[1:])):
            raise ValueError("manufacturer curve current samples must strictly increase.")
        if any(
            band.current_a != point.current_a
            for point, band in zip(self.points, self.operating_band)
        ):
            raise ValueError("manufacturer band currents must match curve-point currents.")
        if not self.source_evidence:
            raise ValueError("manufacturer profile requires at least one source evidence record.")
        if any(
            item.manufacturer.casefold() != self.manufacturer.casefold()
            or item.equipment_model.casefold() != self.equipment_model.casefold()
            for item in self.source_evidence
        ):
            raise ValueError("source evidence manufacturer/model must match the profile.")
        evidence_ids = [item.evidence_id for item in self.source_evidence]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("manufacturer source evidence identities must be unique.")

    def to_characteristic_result(
        self, *, provider_id: str, provider_version: str
    ) -> TCCCharacteristicResult:
        """Create a validated provider result without changing source samples."""
        return TCCCharacteristicResult(
            provider_id=_text(provider_id, "provider_id"),
            provider_version=_text(provider_version, "provider_version"),
            standard=self.standard,
            characteristic_id=self.characteristic_id,
            points=self.points,
            operating_band=self.operating_band,
            source_evidence_ids=tuple(item.evidence_id for item in self.source_evidence),
            source_evidence=self.source_evidence,
        )


class TCCManufacturerCatalogue:
    """Exact-key immutable lookup; deliberately provides no fuzzy model matching."""

    def __init__(self, profiles: Iterable[TCCManufacturerCurveProfile]) -> None:
        values = tuple(profiles)
        if any(not isinstance(item, TCCManufacturerCurveProfile) for item in values):
            raise TypeError("profiles must contain TCCManufacturerCurveProfile values.")
        keys = [
            (
                item.manufacturer.casefold(),
                item.equipment_model.casefold(),
                item.device_family,
                item.characteristic_id.casefold(),
                item.catalogue_revision.casefold(),
            )
            for item in values
        ]
        if len(keys) != len(set(keys)):
            raise ValueError("manufacturer catalogue contains duplicate exact profile identities.")
        self._profiles = values

    @property
    def profiles(self) -> tuple[TCCManufacturerCurveProfile, ...]:
        return self._profiles

    def resolve(
        self, *, manufacturer: str, equipment_model: str,
        device_family: TCCDeviceFamily, characteristic_id: str,
        catalogue_revision: str,
    ) -> TCCManufacturerCurveProfile:
        if not isinstance(device_family, TCCDeviceFamily):
            raise TypeError("device_family must be a TCCDeviceFamily.")
        key = (
            _text(manufacturer, "manufacturer").casefold(),
            _text(equipment_model, "equipment_model").casefold(),
            device_family,
            _text(characteristic_id, "characteristic_id").casefold(),
            _text(catalogue_revision, "catalogue_revision").casefold(),
        )
        matches = tuple(
            item for item in self._profiles
            if (
                item.manufacturer.casefold(),
                item.equipment_model.casefold(),
                item.device_family,
                item.characteristic_id.casefold(),
                item.catalogue_revision.casefold(),
            ) == key
        )
        if len(matches) != 1:
            raise LookupError(
                "No unique manufacturer TCC profile matches the exact manufacturer, "
                "model, family, characteristic and catalogue revision."
            )
        return matches[0]


__all__ = ["TCCManufacturerCurveProfile", "TCCManufacturerCatalogue"]
