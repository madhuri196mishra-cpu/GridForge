"""Immutable commissioning evidence for CT/PT/CVT protection bindings.

This record is Application-owned configuration evidence. It does not own
instrument state, transform MeasurementChannel values, or infer ratios,
polarity, terminal roles, or phase conventions.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Any, Mapping

_ALLOWED_TYPES = frozenset({"CT", "PT", "CVT"})
_ALLOWED_POLARITIES = frozenset({"P1_TO_P2", "P2_TO_P1", "H1_TO_H2", "H2_TO_H1"})
_ALLOWED_PHASES = frozenset({"A", "B", "C", "AB", "BC", "CA", "N", "POSITIVE_SEQUENCE", "NEGATIVE_SEQUENCE", "ZERO_SEQUENCE", "THREE_PHASE"})


@dataclass(frozen=True, slots=True)
class ProtectionInstrumentCommissioning:
    """Versioned, explicit instrument-to-channel commissioning record."""
    commissioning_id: str
    schema_version: int
    instrument_type: str
    instrument_id: str
    binding_id: str
    channel_id: str
    primary_rating: float
    secondary_rating: float
    ratio: float
    polarity_convention: str
    phase_or_sequence: str
    terminal_id: str
    terminal_role: str
    commissioning_revision: str
    metadata: Mapping[str, Any]

    def __post_init__(self) -> None:
        for name in ("commissioning_id", "instrument_id", "binding_id", "channel_id",
                     "terminal_id", "terminal_role", "commissioning_revision"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty explicit identity.")
            object.__setattr__(self, name, value.strip())
        kind = self.instrument_type.strip().upper() if isinstance(self.instrument_type, str) else ""
        if kind not in _ALLOWED_TYPES:
            raise ValueError("instrument_type must be CT, PT or CVT.")
        object.__setattr__(self, "instrument_type", kind)
        if isinstance(self.schema_version, bool) or self.schema_version != 1:
            raise ValueError("Only commissioning schema_version 1 is supported.")
        for name in ("primary_rating", "secondary_rating", "ratio"):
            value = getattr(self, name)
            if isinstance(value, bool):
                raise TypeError(f"{name} must be numeric.")
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"{name} must be numeric.") from exc
            if not isfinite(number) or number <= 0:
                raise ValueError(f"{name} must be finite and positive.")
            object.__setattr__(self, name, number)
        expected = self.primary_rating / self.secondary_rating
        if not isfinite(expected) or abs(expected-self.ratio) > max(1e-9, abs(expected)*1e-9):
            raise ValueError("Explicit ratio must equal primary_rating / secondary_rating.")
        polarity = self.polarity_convention.strip().upper() if isinstance(self.polarity_convention, str) else ""
        if polarity not in _ALLOWED_POLARITIES:
            raise ValueError("polarity_convention must explicitly identify primary/secondary direction.")
        if kind == "CT" and polarity not in {"P1_TO_P2", "P2_TO_P1"}:
            raise ValueError("CT commissioning requires P1/P2 polarity convention.")
        if kind in {"PT", "CVT"} and polarity not in {"H1_TO_H2", "H2_TO_H1"}:
            raise ValueError("PT/CVT commissioning requires H1/H2 polarity convention.")
        object.__setattr__(self, "polarity_convention", polarity)
        phase = self.phase_or_sequence.strip().upper() if isinstance(self.phase_or_sequence, str) else ""
        if phase not in _ALLOWED_PHASES:
            raise ValueError("phase_or_sequence must be explicitly declared.")
        object.__setattr__(self, "phase_or_sequence", phase)
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping.")
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

    def validate_binding(self, binding: Any, channel: Any) -> tuple[str, ...]:
        """Return diagnostics unless binding, channel and commissioning agree exactly."""
        errors: list[str] = []
        if getattr(binding, "binding_id", None) != self.binding_id:
            errors.append("measurement binding identity does not match commissioning record.")
        if getattr(binding, "instrument_id", None) != self.instrument_id:
            errors.append("instrument identity does not match commissioning record.")
        if getattr(binding, "channel_id", None) != self.channel_id:
            errors.append("channel identity does not match commissioning record.")
        if getattr(binding, "instrument_ratio", None) != self.ratio:
            errors.append("binding ratio does not match commissioned ratio.")
        endpoint = getattr(binding, "source_endpoint_reference", None)
        if endpoint is None or getattr(endpoint, "object_id", None) != self.terminal_id:
            errors.append("measurement source equipment identity does not match the commissioned terminal owner.")
        elif getattr(endpoint, "terminal_role", None) != self.terminal_role:
            errors.append("measurement source terminal role does not match commissioning record.")
        measurement_type = str(getattr(binding, "measurement_type", "")).strip().lower()
        expected_measurement = "current" if self.instrument_type == "CT" else "voltage"
        if measurement_type != expected_measurement:
            errors.append(f"{self.instrument_type} must be bound to {expected_measurement} measurement.")
        if self.instrument_type == "CT" and (
            not getattr(binding, "instrument_primary_side", None)
            or not getattr(binding, "instrument_primary_component_fingerprint", None)
        ):
            errors.append("CT binding requires an explicit persisted P1/P2 primary-component association.")
        if getattr(channel, "id", None) != self.channel_id:
            errors.append("authoritative MeasurementChannel identity does not match commissioning record.")
        if getattr(channel, "source_id", None) != self.instrument_id:
            errors.append("MeasurementChannel source identity does not match commissioned instrument.")
        phase = getattr(getattr(channel, "phase", None), "value", getattr(channel, "phase", None))
        if str(phase).upper() != self.phase_or_sequence:
            errors.append("MeasurementChannel phase/sequence does not match commissioning record.")
        signal_type = getattr(getattr(channel, "signal_type", None), "value", getattr(channel, "signal_type", None))
        expected_signal = "CURRENT" if self.instrument_type == "CT" else "VOLTAGE"
        if str(signal_type).upper() != expected_signal:
            errors.append(f"commissioned {self.instrument_type} channel must expose {expected_signal}.")
        expected_polarity = 1.0 if self.polarity_convention in {"P1_TO_P2", "H1_TO_H2"} else -1.0
        if getattr(channel, "polarity", None) != expected_polarity:
            errors.append("MeasurementChannel polarity does not match the commissioned primary/secondary direction.")
        return tuple(errors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "commissioning_id": self.commissioning_id,
            "schema_version": self.schema_version,
            "instrument_type": self.instrument_type,
            "instrument_id": self.instrument_id,
            "binding_id": self.binding_id,
            "channel_id": self.channel_id,
            "primary_rating": self.primary_rating,
            "secondary_rating": self.secondary_rating,
            "ratio": self.ratio,
            "polarity_convention": self.polarity_convention,
            "phase_or_sequence": self.phase_or_sequence,
            "terminal_id": self.terminal_id,
            "terminal_role": self.terminal_role,
            "commissioning_revision": self.commissioning_revision,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProtectionInstrumentCommissioning":
        if not isinstance(value, Mapping):
            raise TypeError("commissioning record must be a mapping.")
        return cls(**dict(value))


__all__ = ["ProtectionInstrumentCommissioning"]
