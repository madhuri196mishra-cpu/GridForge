# Author: Subhendu Mishra
"""Canonical SC/protection measurement binding contract.

The binding is the explicit correlation point between an analysis result,
physical measurement instrumentation, a logical MeasurementChannel, and a
protection RelayInput. It owns no electrical state and performs no conversion
or equipment mutation.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from math import isfinite
from types import MappingProxyType
from typing import Any, Mapping

from core.model import EndpointReference, EquipmentType


def _freeze_metadata_value(value: Any) -> Any:
    """Recursively detach and freeze nested commissioning/persistence metadata."""
    if isinstance(value, Mapping):
        return MappingProxyType({
            key: _freeze_metadata_value(item) for key, item in value.items()
        })
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_metadata_value(item) for item in value)
    return value


def _thaw_metadata_value(value: Any) -> Any:
    """Return detached JSON-compatible containers without changing evidence values."""
    if isinstance(value, Mapping):
        return {
            key: _thaw_metadata_value(item) for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_thaw_metadata_value(item) for item in value]
    return value



@dataclass(frozen=True, slots=True)
class ProtectionMeasurementBinding:
    """Immutable, correlation-complete protection measurement binding."""

    binding_id: str
    protection_element_id: str
    source_equipment_id: str
    source_endpoint_reference: EndpointReference
    electrical_side: str
    measurement_type: str
    phase_or_sequence: str
    result_quantity: str
    instrument_id: str
    instrument_ratio: float
    channel_id: str
    relay_input_id: str
    metadata: Mapping[str, Any] = field(default_factory=dict)
    instrument_primary_side: str | None = None
    instrument_primary_component_fingerprint: str | None = None

    def __post_init__(self) -> None:
        for name in (
            "binding_id", "protection_element_id", "source_equipment_id",
            "electrical_side", "measurement_type", "phase_or_sequence",
            "result_quantity", "instrument_id", "channel_id", "relay_input_id",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            object.__setattr__(self, name, value.strip())

        if not isinstance(self.source_endpoint_reference, EndpointReference):
            raise TypeError("source_endpoint_reference must be a canonical EndpointReference.")
        if self.source_endpoint_reference.object_id != self.source_equipment_id:
            raise ValueError("source_endpoint_reference identity must match source_equipment_id.")

        ratio = float(self.instrument_ratio)
        if not isfinite(ratio) or ratio <= 0.0:
            raise ValueError("instrument_ratio must be positive.")
        object.__setattr__(self, "instrument_ratio", ratio)

        if self.instrument_primary_side is not None:
            if not isinstance(self.instrument_primary_side, str) or self.instrument_primary_side.strip().upper() not in {"P1", "P2"}:
                raise ValueError("instrument_primary_side must be P1, P2, or None.")
            object.__setattr__(self, "instrument_primary_side", self.instrument_primary_side.strip().upper())
        if self.instrument_primary_component_fingerprint is not None:
            if (
                not isinstance(self.instrument_primary_component_fingerprint, str)
                or not self.instrument_primary_component_fingerprint.strip()
            ):
                raise ValueError("instrument_primary_component_fingerprint must be a non-empty string or None.")
            object.__setattr__(
                self, "instrument_primary_component_fingerprint",
                self.instrument_primary_component_fingerprint.strip(),
            )
        if (self.instrument_primary_side is not None) != (self.instrument_primary_component_fingerprint is not None):
            raise ValueError("CT primary-side association requires both side and component fingerprint.")
        if self.instrument_primary_side is not None:
            if self.measurement_type.strip().lower() != "current":
                raise ValueError("CT primary-side association is valid only for current measurement bindings.")
            prefix = "ct-primary-component:v1:"
            digest = self.instrument_primary_component_fingerprint.removeprefix(prefix)
            if (
                not self.instrument_primary_component_fingerprint.startswith(prefix)
                or len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
            ):
                raise ValueError("instrument_primary_component_fingerprint must use the canonical v1 SHA-256 form.")
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping.")
        history = self.metadata.get("instrument_commissioning_history", ())
        if not isinstance(history, (list, tuple)):
            raise TypeError("Persisted commissioning history must be a list or tuple of mappings.")
        if any(not isinstance(item, Mapping) for item in history):
            raise TypeError("Every persisted commissioning history entry must be a mapping.")
        object.__setattr__(
            self, "metadata", _freeze_metadata_value(self.metadata)
        )

    @property
    def source_terminal_id(self) -> str:
        """Compatibility identity derived from the canonical source endpoint."""
        return str(self.source_endpoint_reference)

    @property
    def source_terminal_reference(self) -> EndpointReference:
        """Compatibility alias; source endpoints may be terminals or Bus attachments."""
        return self.source_endpoint_reference

    @classmethod
    def from_explicit_references(
        cls,
        *,
        binding_id: str,
        source_equipment: Any,
        source_terminal: Any = None,
        source_endpoint: EndpointReference | None = None,
        electrical_side: str,
        measurement_type: str,
        phase_or_sequence: str,
        result_quantity: str,
        instrument: Any,
        channel: Any,
        relay_input: Any,
        protection_element_id: str,
        instrument_ratio: float | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> "ProtectionMeasurementBinding":
        """Build a binding from explicitly supplied identities and ratio.

        The ratio is an explicit input to the binding factory. It is never
        inferred from CT/PT/CVT class names, terminal ordering, or collection
        position.
        """
        source_equipment_id = getattr(source_equipment, "id", None)
        if not isinstance(source_equipment_id, str) or not source_equipment_id.strip():
            raise ValueError("source_equipment must expose a non-empty stable id.")

        if source_endpoint is not None and source_terminal is not None:
            raise ValueError("Supply source_endpoint or source_terminal, not both.")
        source = source_endpoint if source_endpoint is not None else source_terminal
        if isinstance(source, EndpointReference):
            endpoint = source
        elif source is not None:
            owner = getattr(source, "owner", None)
            owner_id = getattr(owner, "id", None)
            owner_type = getattr(owner, "TYPE", None)
            role = getattr(source, "role", None)
            if not isinstance(owner_id, str) or not owner_id.strip() or not isinstance(role, str) or not role.strip():
                raise ValueError("source terminal must expose owner identity and explicit role.")
            try:
                endpoint = EndpointReference.terminal(
                    equipment_type=EquipmentType(str(owner_type).strip().lower()),
                    equipment_id=owner_id,
                    terminal_role=role,
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Unsupported source terminal equipment type: {owner_type!r}") from exc
        else:
            raise ValueError("An explicit source_endpoint or source_terminal is required.")

        ids: dict[str, str] = {}
        for name, obj in {"instrument": instrument, "channel": channel, "relay_input": relay_input}.items():
            object_id = getattr(obj, "id", None)
            if not isinstance(object_id, str) or not object_id.strip():
                raise ValueError(f"{name} must expose a non-empty stable id.")
            ids[name] = object_id.strip()

        if endpoint.object_id != source_equipment_id.strip():
            raise ValueError("source_endpoint does not belong to source_equipment.")

        if instrument_ratio is None:
            raise ValueError("instrument_ratio must be explicitly supplied; inference is not permitted.")

        return cls(
            binding_id=binding_id,
            protection_element_id=protection_element_id,
            source_equipment_id=source_equipment_id.strip(),
            source_endpoint_reference=endpoint,
            electrical_side=electrical_side,
            measurement_type=measurement_type,
            phase_or_sequence=phase_or_sequence,
            result_quantity=result_quantity,
            instrument_id=ids["instrument"],
            instrument_ratio=instrument_ratio,
            channel_id=ids["channel"],
            relay_input_id=ids["relay_input"],
            metadata=metadata or {},
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a detached persistence representation."""
        return {
            "binding_id": self.binding_id,
            "protection_element_id": self.protection_element_id,
            "source_equipment_id": self.source_equipment_id,
            "source_endpoint_reference": dict(self.source_endpoint_reference.to_mapping()),
            "electrical_side": self.electrical_side,
            "measurement_type": self.measurement_type,
            "phase_or_sequence": self.phase_or_sequence,
            "result_quantity": self.result_quantity,
            "instrument_id": self.instrument_id,
            "instrument_ratio": self.instrument_ratio,
            "channel_id": self.channel_id,
            "relay_input_id": self.relay_input_id,
            "metadata": _thaw_metadata_value(self.metadata),
            "instrument_primary_side": self.instrument_primary_side,
            "instrument_primary_component_fingerprint": self.instrument_primary_component_fingerprint,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtectionMeasurementBinding":
        """Restore a binding without resolving or guessing live equipment."""
        if not isinstance(data, Mapping):
            raise TypeError("protection measurement binding must be a mapping.")
        endpoint_data = data.get("source_endpoint_reference", data.get("source_terminal_reference"))
        if not isinstance(endpoint_data, Mapping):
            raise TypeError("source_endpoint_reference must be a mapping.")
        from core.model.endpoint_reference import EndpointReferenceKind

        kind = EndpointReferenceKind(endpoint_data["kind"])
        if kind is EndpointReferenceKind.TERMINAL:
            endpoint = EndpointReference.terminal(
                equipment_type=EquipmentType(endpoint_data["equipment_type"]),
                equipment_id=endpoint_data["object_id"],
                terminal_role=endpoint_data["terminal_role"],
            )
        elif kind is EndpointReferenceKind.BUS:
            endpoint = EndpointReference.bus(
                bus_id=endpoint_data["object_id"],
                attachment_id=endpoint_data["attachment_id"],
            )
        else:
            raise ValueError("Protection measurement source endpoint kind is unsupported.")
        return cls(
            binding_id=data["binding_id"],
            protection_element_id=data["protection_element_id"],
            source_equipment_id=data["source_equipment_id"],
            source_endpoint_reference=endpoint,
            electrical_side=data["electrical_side"],
            measurement_type=data["measurement_type"],
            phase_or_sequence=data["phase_or_sequence"],
            result_quantity=data["result_quantity"],
            instrument_id=data["instrument_id"],
            instrument_ratio=data["instrument_ratio"],
            channel_id=data["channel_id"],
            relay_input_id=data["relay_input_id"],
            metadata=data.get("metadata", {}),
            instrument_primary_side=data.get("instrument_primary_side"),
            instrument_primary_component_fingerprint=data.get("instrument_primary_component_fingerprint"),
        )

    def with_commissioning(self, record: Any) -> "ProtectionMeasurementBinding":
        """Return a new persisted binding carrying explicit commissioning evidence."""
        from core.protection.instrument_commissioning import ProtectionInstrumentCommissioning
        if not isinstance(record, ProtectionInstrumentCommissioning):
            raise TypeError("record must be ProtectionInstrumentCommissioning.")
        if not record.is_qualified:
            raise ValueError("Legacy-unqualified schema-v1 evidence cannot replace or validate commissioning.")
        if (
            record.binding_id != self.binding_id
            or record.instrument_id != self.instrument_id
            or record.channel_id != self.channel_id
            or record.ratio != self.instrument_ratio
        ):
            raise ValueError("Commissioning record identity/ratio does not match this measurement binding.")
        metadata = _thaw_metadata_value(self.metadata)
        previous = metadata.get("instrument_commissioning")
        if previous is not None:
            if not isinstance(previous, Mapping):
                raise TypeError("Persisted commissioning evidence must be a mapping.")
            retained_history = metadata.get("instrument_commissioning_history", ())
            if not isinstance(retained_history, (list, tuple)):
                raise TypeError("Persisted commissioning history must be a list or tuple of mappings.")
            if any(not isinstance(item, Mapping) for item in retained_history):
                raise TypeError("Every persisted commissioning history entry must be a mapping.")
            history = [_thaw_metadata_value(item) for item in retained_history]
            history.append(_thaw_metadata_value(previous))
            metadata["instrument_commissioning_history"] = history
        metadata["instrument_commissioning"] = record.to_dict()
        metadata["instrument_commissioning_status"] = record.qualification_status
        return replace(self, metadata=metadata)

    @property
    def commissioning_record(self):
        """Restore optional versioned commissioning evidence from persisted metadata."""
        raw = self.metadata.get("instrument_commissioning")
        if raw is None:
            return None
        from core.protection.instrument_commissioning import ProtectionInstrumentCommissioning
        return ProtectionInstrumentCommissioning.from_dict(raw)

    @property
    def commissioning_status(self) -> str:
        record = self.commissioning_record
        return "NOT COMMISSIONED" if record is None else record.qualification_status

    @property
    def commissioning_history(self) -> tuple[Mapping[str, Any], ...]:
        history = self.metadata.get("instrument_commissioning_history", ())
        if not isinstance(history, (tuple, list)) or any(not isinstance(item, Mapping) for item in history):
            raise ValueError("Persisted commissioning history must be a sequence of mappings.")
        return tuple(MappingProxyType(dict(item)) for item in history)

    def with_transformer_differential_association_lifecycle(self, record: Any) -> "ProtectionMeasurementBinding":
        """Return a replacement binding with a revisioned 87T association record.

        Prior lifecycle evidence is retained in metadata history. The binding
        itself remains immutable; callers must persist the returned value
        through ProtectionProjectConfiguration.replace_measurement_binding().
        """
        from core.protection.transformer_differential_association_lifecycle import (
            TransformerDifferentialAssociationLifecycle,
        )
        if not isinstance(record, TransformerDifferentialAssociationLifecycle):
            raise TypeError("record must be TransformerDifferentialAssociationLifecycle.")
        if (
            record.binding_id != self.binding_id
            or record.ct_id != self.instrument_id
            or record.transformer_id != self.source_equipment_id
        ):
            raise ValueError("Transformer differential association lifecycle identity does not match this binding.")
        metadata = _thaw_metadata_value(self.metadata)
        previous = metadata.get("transformer_differential_association_lifecycle")
        if previous is not None:
            history = metadata.get("transformer_differential_association_lifecycle_history", ())
            if not isinstance(history, (list, tuple)) or any(not isinstance(item, Mapping) for item in history):
                raise TypeError("Transformer differential association lifecycle history is invalid.")
            retained = [_thaw_metadata_value(item) for item in history]
            retained.append(_thaw_metadata_value(previous))
            metadata["transformer_differential_association_lifecycle_history"] = retained
        metadata["transformer_differential_association_lifecycle"] = record.to_dict()
        return replace(self, metadata=metadata)

    @property
    def transformer_differential_association_lifecycle(self):
        """Restore the current optional revisioned transformer association record."""
        raw = self.metadata.get("transformer_differential_association_lifecycle")
        if raw is None:
            return None
        from core.protection.transformer_differential_association_lifecycle import (
            TransformerDifferentialAssociationLifecycle,
        )
        return TransformerDifferentialAssociationLifecycle.from_dict(raw)

    @property
    def transformer_differential_association_lifecycle_history(self) -> tuple[Mapping[str, Any], ...]:
        history = self.metadata.get("transformer_differential_association_lifecycle_history", ())
        if not isinstance(history, (tuple, list)) or any(not isinstance(item, Mapping) for item in history):
            raise ValueError("Transformer differential association lifecycle history is invalid.")
        return tuple(MappingProxyType(dict(item)) for item in history)

    def invalidate_transformer_differential_association(self, reason: str) -> "ProtectionMeasurementBinding":
        """Return a binding with the current association explicitly invalidated."""
        record = self.transformer_differential_association_lifecycle
        if record is None:
            raise ValueError("No transformer differential association lifecycle is persisted.")
        return self.with_transformer_differential_association_lifecycle(record.invalidate(reason))

    def correlation_key(self) -> tuple[str, str, str, str, str]:
        """Return the stable correlation identity for result mapping."""
        return (
            self.source_equipment_id,
            self.source_terminal_id,
            self.electrical_side,
            self.measurement_type,
            self.result_quantity,
        )


__all__ = ["ProtectionMeasurementBinding"]
