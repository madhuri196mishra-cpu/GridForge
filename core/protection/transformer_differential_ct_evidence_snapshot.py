"""Deterministic live CT and commissioning evidence snapshot for transformer 87T.

This module captures existing Core CT identity/nameplate state and existing
ProtectionMeasurementBinding commissioning provenance. It does not create or
approve commissioning, infer winding associations, calculate compensation, or
authorize differential protection execution.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from typing import Any, Mapping, Sequence

from core.model.ct import CurrentTransformer
from core.model.transformer import Transformer
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding


SCHEMA_VERSION = 1


class TransformerDifferentialCTSnapshotStatus(str, Enum):
    COMPLETE = "COMPLETE"
    UNQUALIFIED = "UNQUALIFIED"


@dataclass(frozen=True, slots=True)
class TransformerDifferentialCTEvidenceSnapshot:
    """Immutable snapshot of exact CT identity and its persisted commissioning."""

    schema_version: int
    scheme_id: str
    transformer_id: str
    transformer_incarnation_id: str | None
    binding_id: str
    ct_id: str
    ct_incarnation_id: str | None
    primary_rated_current_a: float
    secondary_rated_current_a: float
    ratio: float
    polarity: str
    in_service: bool
    primary_side: str | None
    primary_component_fingerprint: str | None
    source_endpoint: Mapping[str, Any]
    commissioning_record: Mapping[str, Any] | None
    commissioning_history: tuple[Mapping[str, Any], ...]
    status: TransformerDifferentialCTSnapshotStatus
    diagnostics: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TransformerDifferentialCTEvidenceSnapshotSet:
    """Canonical fingerprint over all CT members of one transformer scheme."""

    schema_version: int
    scheme_id: str
    transformer_id: str
    transformer_incarnation_id: str | None
    snapshots: tuple[TransformerDifferentialCTEvidenceSnapshot, ...]
    fingerprint: str
    status: TransformerDifferentialCTSnapshotStatus
    diagnostics: tuple[str, ...]


def _canonical_fingerprint(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return sha256(encoded.encode("utf-8")).hexdigest()


def _binding_snapshot(
    *,
    scheme_id: str,
    transformer: Transformer,
    binding: ProtectionMeasurementBinding,
    current_transformers: Mapping[str, CurrentTransformer],
) -> TransformerDifferentialCTEvidenceSnapshot:
    diagnostics: list[str] = []
    ct = current_transformers.get(binding.instrument_id)
    if not isinstance(ct, CurrentTransformer) or ct.id != binding.instrument_id:
        raise ValueError(
            f"Binding {binding.binding_id} does not resolve to its exact live Core CT."
        )

    commissioning = binding.commissioning_record
    commissioning_payload = commissioning.to_dict() if commissioning is not None else None
    history = tuple(dict(item) for item in binding.commissioning_history)
    if ct.equipment_incarnation_id is None:
        diagnostics.append("Live CT has no qualified equipment incarnation identity.")
    if transformer.equipment_incarnation_id is None:
        diagnostics.append("Protected transformer has no qualified equipment incarnation identity.")
    if binding.instrument_primary_side not in {"P1", "P2"}:
        diagnostics.append("CT primary-side association is missing or unqualified.")
    if not binding.instrument_primary_component_fingerprint:
        diagnostics.append("CT primary-component topology fingerprint is missing.")
    if commissioning is None:
        diagnostics.append("Explicit CT commissioning evidence is absent.")
    else:
        if commissioning.instrument_type != "CT":
            diagnostics.append("Commissioning record is not CT commissioning evidence.")
        if commissioning.instrument_id != ct.id:
            diagnostics.append("Commissioning CT identity does not match the live CT.")
        if commissioning.binding_id != binding.binding_id:
            diagnostics.append("Commissioning binding identity does not match.")
        if commissioning.ratio != binding.instrument_ratio or commissioning.ratio != ct.ratio:
            diagnostics.append("Commissioned, bound and live CT ratios do not agree.")
        if commissioning.primary_rating != ct.primary_rated_current_a:
            diagnostics.append("Commissioned primary CT rating differs from live nameplate.")
        if commissioning.secondary_rating != ct.secondary_rated_current_a:
            diagnostics.append("Commissioned secondary CT rating differs from live nameplate.")
        expected_polarity = "P1_TO_P2" if str(ct.polarity.value) == "P1_P2" else "P2_TO_P1"
        if commissioning.polarity_convention != expected_polarity:
            diagnostics.append("Commissioned CT polarity differs from live Core polarity.")
        if not commissioning.is_qualified:
            diagnostics.append("Schema-v1 commissioning remains legacy-unqualified.")
    endpoint = dict(binding.source_endpoint_reference.to_mapping())
    status = (
        TransformerDifferentialCTSnapshotStatus.UNQUALIFIED
        if diagnostics else TransformerDifferentialCTSnapshotStatus.COMPLETE
    )
    return TransformerDifferentialCTEvidenceSnapshot(
        schema_version=SCHEMA_VERSION,
        scheme_id=scheme_id,
        transformer_id=transformer.id,
        transformer_incarnation_id=transformer.equipment_incarnation_id,
        binding_id=binding.binding_id,
        ct_id=ct.id,
        ct_incarnation_id=ct.equipment_incarnation_id,
        primary_rated_current_a=ct.primary_rated_current_a,
        secondary_rated_current_a=ct.secondary_rated_current_a,
        ratio=ct.ratio,
        polarity=str(ct.polarity.value),
        in_service=ct.in_service,
        primary_side=binding.instrument_primary_side,
        primary_component_fingerprint=binding.instrument_primary_component_fingerprint,
        source_endpoint=endpoint,
        commissioning_record=commissioning_payload,
        commissioning_history=history,
        status=status,
        diagnostics=tuple(diagnostics),
    )


def build_transformer_differential_ct_evidence_snapshot(
    *,
    scheme_id: str,
    transformer: Transformer,
    bindings: Sequence[ProtectionMeasurementBinding],
    current_transformers: Mapping[str, CurrentTransformer],
) -> TransformerDifferentialCTEvidenceSnapshotSet:
    """Capture exact live CT and commissioning evidence without mutation.

    Callers must supply the scheme's explicit bindings and the authoritative
    current CT registry. Missing or replaced CT identities are rejected rather
    than silently rebound. Winding-side and HV/LV association evidence remains
    a separate explicit contract and is not inferred by this snapshot.
    """
    if not isinstance(scheme_id, str) or not scheme_id.strip():
        raise ValueError("scheme_id must be a non-empty string.")
    if not isinstance(transformer, Transformer):
        raise TypeError("transformer must be the exact Core Transformer.")
    if not isinstance(current_transformers, Mapping):
        raise TypeError("current_transformers must be the authoritative CT mapping.")
    if not isinstance(bindings, (list, tuple)) or not bindings:
        raise ValueError("At least one explicit CT measurement binding is required.")
    if any(not isinstance(item, ProtectionMeasurementBinding) for item in bindings):
        raise TypeError("Every CT member must be a ProtectionMeasurementBinding.")
    binding_ids = [item.binding_id for item in bindings]
    if len(binding_ids) != len(set(binding_ids)):
        raise ValueError("Duplicate CT measurement binding IDs are not permitted.")

    snapshots = tuple(sorted(
        (
            _binding_snapshot(
                scheme_id=scheme_id.strip(),
                transformer=transformer,
                binding=binding,
                current_transformers=current_transformers,
            )
            for binding in bindings
        ),
        key=lambda item: item.binding_id,
    ))
    payload = {
        "schema_version": SCHEMA_VERSION,
        "scheme_id": scheme_id.strip(),
        "transformer_id": transformer.id,
        "transformer_incarnation_id": transformer.equipment_incarnation_id,
        "snapshots": [
            {
                "binding_id": item.binding_id,
                "ct_id": item.ct_id,
                "ct_incarnation_id": item.ct_incarnation_id,
                "primary_rated_current_a": item.primary_rated_current_a,
                "secondary_rated_current_a": item.secondary_rated_current_a,
                "ratio": item.ratio,
                "polarity": item.polarity,
                "in_service": item.in_service,
                "primary_side": item.primary_side,
                "primary_component_fingerprint": item.primary_component_fingerprint,
                "source_endpoint": dict(item.source_endpoint),
                "commissioning_record": (
                    dict(item.commissioning_record)
                    if item.commissioning_record is not None else None
                ),
                "commissioning_history": [dict(record) for record in item.commissioning_history],
            }
            for item in snapshots
        ],
    }
    fingerprint = _canonical_fingerprint(payload)
    diagnostics = tuple(
        f"{item.binding_id}: {diagnostic}"
        for item in snapshots for diagnostic in item.diagnostics
    )
    status = (
        TransformerDifferentialCTSnapshotStatus.UNQUALIFIED
        if diagnostics else TransformerDifferentialCTSnapshotStatus.COMPLETE
    )
    return TransformerDifferentialCTEvidenceSnapshotSet(
        schema_version=SCHEMA_VERSION,
        scheme_id=scheme_id.strip(),
        transformer_id=transformer.id,
        transformer_incarnation_id=transformer.equipment_incarnation_id,
        snapshots=snapshots,
        fingerprint=fingerprint,
        status=status,
        diagnostics=diagnostics,
    )


__all__ = [
    "TransformerDifferentialCTSnapshotStatus",
    "TransformerDifferentialCTEvidenceSnapshot",
    "TransformerDifferentialCTEvidenceSnapshotSet",
    "build_transformer_differential_ct_evidence_snapshot",
]
