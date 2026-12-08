"""Versioned evidence for reducing Core Transformer models to transient branches."""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
import hashlib
import json
import math
from types import MappingProxyType
from typing import Any, Mapping


def _canonical_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return _canonical_value(value.value)
    if isinstance(value, complex):
        if not math.isfinite(value.real) or not math.isfinite(value.imag):
            raise ValueError("Transformer applicability evidence contains non-finite complex data.")
        return {"real": float(value.real), "imag": float(value.imag)}
    if isinstance(value, Mapping):
        normalized = {}
        for key, item in value.items():
            if not isinstance(key, (str, int)):
                raise TypeError("Transformer applicability mapping keys must be strings or integers.")
            normalized[str(key)] = _canonical_value(item)
        return {key: normalized[key] for key in sorted(normalized)}
    if isinstance(value, (tuple, list)):
        return [_canonical_value(item) for item in value]
    if is_dataclass(value) and not isinstance(value, type):
        return {item.name: _canonical_value(getattr(value, item.name)) for item in fields(value)}
    if value is None or type(value) in (str, bool, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Transformer applicability evidence contains a non-finite number.")
        return float(value)
    raise TypeError(f"Unsupported Transformer applicability evidence type: {type(value).__name__}.")


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(item) for item in value)
    return value


@dataclass(frozen=True, slots=True)
class TransformerModelApplicabilityManifest:
    """Immutable per-Transformer classical positive-sequence reduction evidence."""

    equipment_id: str
    source_configuration: Mapping[str, Any]
    source_configuration_fingerprint: str
    consumed_fields: tuple[str, ...]
    reduced_fields: tuple[str, ...]
    model_scope: str = "classical_positive_sequence_two_terminal"
    schema_version: int = 1
    source_revision: tuple[int, int, int, int] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.equipment_id, str) or not self.equipment_id.strip():
            raise ValueError("Transformer applicability equipment_id must be non-empty.")
        if not isinstance(self.source_configuration, Mapping):
            raise TypeError("Transformer applicability source_configuration must be a mapping.")
        canonical = _canonical_value(self.source_configuration)
        digest = hashlib.sha256(
            json.dumps(canonical, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        ).hexdigest()
        if self.source_configuration_fingerprint != digest:
            raise ValueError("Transformer applicability fingerprint does not match its source configuration.")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version != 1:
            raise ValueError("Unsupported Transformer applicability manifest schema.")
        if self.model_scope != "classical_positive_sequence_two_terminal":
            raise ValueError("Unsupported Transformer transient model scope.")
        consumed = tuple(self.consumed_fields)
        reduced = tuple(self.reduced_fields)
        if not consumed or len(consumed) != len(set(consumed)):
            raise ValueError("Transformer consumed_fields must be non-empty and unique.")
        if not reduced or len(reduced) != len(set(reduced)) or set(consumed) & set(reduced):
            raise ValueError("Transformer reduced_fields must be non-empty, unique and disjoint from consumed_fields.")
        if any(not isinstance(item, str) or not item.strip() for item in (*consumed, *reduced)):
            raise ValueError("Transformer applicability field names must be non-empty strings.")
        if canonical.get("equipment_id") != self.equipment_id.strip():
            raise ValueError("Transformer applicability source identity does not match equipment_id.")
        if set(consumed) | set(reduced) != set(canonical) - {"equipment_id"}:
            raise ValueError("Transformer consumed/reduced field declarations must cover the complete captured configuration.")
        if self.source_revision is not None:
            revision = tuple(self.source_revision)
            if len(revision) != 4 or any(
                isinstance(value, bool) or not isinstance(value, int) or value < 0
                for value in revision
            ):
                raise ValueError("Transformer applicability source_revision must contain four non-negative integers.")
            object.__setattr__(self, "source_revision", revision)
        object.__setattr__(self, "equipment_id", self.equipment_id.strip())
        object.__setattr__(self, "source_configuration", _freeze(canonical))
        object.__setattr__(self, "consumed_fields", consumed)
        object.__setattr__(self, "reduced_fields", reduced)

    @classmethod
    def from_transformer(cls, transformer: Any, *, from_bus_id: str, to_bus_id: str):
        if not isinstance(from_bus_id, str) or not from_bus_id.strip():
            raise ValueError("Transformer applicability requires a canonical FROM Bus identity.")
        if not isinstance(to_bus_id, str) or not to_bus_id.strip() or from_bus_id == to_bus_id:
            raise ValueError("Transformer applicability requires a distinct canonical TO Bus identity.")
        field_names = (
            "impedance_basis", "impedance_base_mva", "impedance_base_voltage_kv",
            "rated_mva", "r", "x", "b", "tap", "shift", "in_service",
            "hv_winding_connection", "lv_winding_connection",
            "hv_terminal_role", "lv_terminal_role", "hv_phase_roles", "lv_phase_roles",
            "hv_neutral_terminal_role", "lv_neutral_terminal_role",
            "hv_neutral_grounding_impedance_ohm", "lv_neutral_grounding_impedance_ohm",
            "hv_neutral_earth_return_impedance_ohm", "lv_neutral_earth_return_impedance_ohm",
            "impedance_reference_winding", "zero_sequence_resistance_ohm",
            "zero_sequence_reactance_ohm", "core_construction", "zero_sequence_test_basis",
            "vector_group_configuration", "zero_sequence_test_configuration",
            "zero_sequence_two_winding_test_data", "phase_domain_terminal_admittance_siemens",
            "zero_sequence_multiport_evidence", "phase_domain_delta_loop_states",
            "phase_domain_multiport_tap_ratio", "phase_domain_multiport_phase_shift_rad",
        )
        equipment_id = getattr(transformer, "id", None)
        if not isinstance(equipment_id, str) or not equipment_id.strip():
            raise ValueError("Transformer applicability requires a canonical equipment identity.")
        configuration = {
            "equipment_id": equipment_id,
            "from_bus_id": from_bus_id.strip(),
            "to_bus_id": to_bus_id.strip(),
        }
        for name in field_names:
            if not hasattr(transformer, name):
                raise ValueError(f"Transformer {equipment_id!r} lacks required source evidence {name!r}.")
            configuration[name] = getattr(transformer, name)
        canonical = _canonical_value(configuration)
        fingerprint = hashlib.sha256(
            json.dumps(canonical, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        ).hexdigest()
        consumed = (
            "from_bus_id", "to_bus_id", "impedance_basis", "impedance_base_mva",
            "impedance_base_voltage_kv", "r", "x", "b", "tap", "shift", "in_service",
        )
        reduced = tuple(name for name in field_names if name not in consumed)
        return cls(
            equipment_id=equipment_id,
            source_configuration=canonical,
            source_configuration_fingerprint=fingerprint,
            consumed_fields=consumed,
            reduced_fields=reduced,
        )

    def bind_source_revision(self, source_revision: tuple[int, int, int, int]):
        return TransformerModelApplicabilityManifest(
            equipment_id=self.equipment_id,
            source_configuration=self.source_configuration,
            source_configuration_fingerprint=self.source_configuration_fingerprint,
            consumed_fields=self.consumed_fields,
            reduced_fields=self.reduced_fields,
            model_scope=self.model_scope,
            schema_version=self.schema_version,
            source_revision=source_revision,
        )

    def as_dict(self) -> Mapping[str, Any]:
        return _freeze({
            "schema_version": self.schema_version,
            "equipment_id": self.equipment_id,
            "model_scope": self.model_scope,
            "source_configuration_fingerprint": self.source_configuration_fingerprint,
            "source_revision": self.source_revision,
            "source_configuration": self.source_configuration,
            "consumed_fields": self.consumed_fields,
            "reduced_fields": self.reduced_fields,
            "unsupported_physics": (
                "zero_sequence", "phase_domain_multiport",
                "neutral_and_earth_return", "delta_loop",
            ),
            "applicability": (
                "The current classical transient solver consumes only the scalar "
                "positive-sequence two-terminal Transformer branch."
            ),
        })


__all__ = ["TransformerModelApplicabilityManifest"]
